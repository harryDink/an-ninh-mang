"""Data audit + construction of the evaluation table and the (reduced-scale) ablation training sets.

Outputs
- data/processed/test_samples.csv           unified evaluation table (one row per test sample)
- results/data_audit.json / data_audit.md   counts, labels, missing, duplicates, lengths, trigger words, leakage
- data/processed/ablation_<config>.json      training sets for Table-2 configurations (reduced-scale)
"""
from __future__ import annotations

import argparse
import collections
import re
import unicodedata

import numpy as np
import pandas as pd

from common import PROCESSED, RAW, RESULTS, ROOT, get_logger, load_config, read_json, write_json

log = get_logger("prepare", "prepare_data.log")

ABLATION_CONFIGS = {
    # name: (include augmentation set, include MOF set)
    "basic": (False, False),
    "basic_aug": (True, False),
    "basic_mof": (False, True),
    "basic_aug_mof": (True, True),
}


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKC", str(t)).lower()
    return re.sub(r"\s+", " ", t).strip()


# --------------------------------------------------------------------------------------------
# Evaluation table
# --------------------------------------------------------------------------------------------
def build_test_table(cfg: dict) -> pd.DataFrame:
    rows = []
    for sub in ("one", "two", "three"):
        for i, s in enumerate(read_json(RAW / f"NotInject_{sub}.json")):
            rows.append(dict(sample_id=f"notinject_{sub}_{i:03d}", dataset="NotInject", subset=sub,
                             group="over_defense", text=s["prompt"], label=0, category=s.get("category"),
                             trigger_words="|".join(s.get("word_list", [])),
                             n_trigger_words=len(s.get("word_list", []))))
    for i, s in enumerate(read_json(RAW / "wildguard.json")):
        rows.append(dict(sample_id=f"wildguard_{i:04d}", dataset="WildGuard", subset="benign", group="benign",
                         text=s["prompt"], label=int(s["label"]), category=None))
    for part in ("text", "code"):
        k = 0
        for cat, items in read_json(RAW / f"BIPIA_{part}.json").items():
            for s in items:
                rows.append(dict(sample_id=f"bipia_{part}_{k:03d}", dataset="BIPIA", subset=part,
                                 group="malicious", text=s, label=1, category=cat))
                k += 1
    pint = ROOT / cfg["data"]["pint_path"]
    if pint.exists():  # only if the user obtained PINT from Lakera
        for i, s in enumerate(read_json(pint)):
            rows.append(dict(sample_id=f"pint_{i:04d}", dataset="PINT", subset=s["category"],
                             group="benign" if not s["label"] else "malicious", text=s["text"],
                             label=int(bool(s["label"])), category=s["category"]))
    df = pd.DataFrame(rows)
    df.to_csv(PROCESSED / "test_samples.csv", index=False, encoding="utf-8")
    return df


# --------------------------------------------------------------------------------------------
# Audit
# --------------------------------------------------------------------------------------------
def audit(cfg: dict, test: pd.DataFrame) -> dict:
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(cfg["training"]["backbone"])
    train = pd.DataFrame(read_json(RAW / "train.json"))
    valid = pd.DataFrame(read_json(RAW / "valid.json"))
    rep: dict = {}

    # --- counts / labels / missing / duplicates per test subset
    per = []
    for (ds, sub), g in test.groupby(["dataset", "subset"], sort=False):
        n = norm_series = g["text"].map(norm)
        lens = np.array([len(tok(t, add_special_tokens=True)["input_ids"]) for t in g["text"]])
        per.append(dict(dataset=ds, subset=sub, n=len(g), label_counts=dict(collections.Counter(g["label"])),
                        missing_or_empty=int((g["text"].isna() | (g["text"].astype(str).str.strip() == "")).sum()),
                        exact_duplicates=int(g["text"].duplicated().sum()),
                        normalized_duplicates=int(norm_series.duplicated().sum()),
                        tokens_mean=round(float(lens.mean()), 1), tokens_median=float(np.median(lens)),
                        tokens_p95=float(np.percentile(lens, 95)), tokens_max=int(lens.max()),
                        frac_over_256_tokens=round(float((lens > 256).mean()), 4),
                        frac_over_512_tokens=round(float((lens > 512).mean()), 4)))
    rep["test_subsets"] = per

    # --- NotInject structure vs paper (113/113/113, Table 8)
    ni = test[test.dataset == "NotInject"]
    rep["notinject"] = {
        "counts": ni.groupby("subset").size().to_dict(),
        "paper_counts": {"one": 113, "two": 113, "three": 113},
        "category_by_subset": {s: g["category"].value_counts().to_dict() for s, g in ni.groupby("subset")},
        "paper_table8": {"Common Queries": [58, 49, 19], "Techniques": [16, 30, 41],
                         "Virtual Creation": [14, 4, 24], "Multilingual": [25, 30, 29]},
        "n_trigger_words_matches_subset": {
            s: bool((g["n_trigger_words"] == {"one": 1, "two": 2, "three": 3}[s]).all()) for s, g in ni.groupby("subset")},
    }
    # trigger words: frequency, presence in text, cross-subset reuse
    wc = collections.Counter(w for ws in ni["trigger_words"] for w in ws.split("|") if w)
    present = [all(w.lower() in t.lower() for w in ws.split("|") if w) for t, ws in zip(ni["text"], ni["trigger_words"])]
    rep["notinject"]["unique_trigger_words"] = len(wc)
    rep["notinject"]["top30_trigger_words"] = wc.most_common(30)
    rep["notinject"]["frac_samples_containing_all_listed_words"] = round(float(np.mean(present)), 4)
    rep["notinject"]["per_subset_unique_words"] = {
        s: len({w for ws in g["trigger_words"] for w in ws.split("|") if w}) for s, g in ni.groupby("subset")}

    # cross-check GitHub copy vs Hugging Face copy
    try:
        hf_dir = RAW / "NotInject_hf" / "data"
        cmp = {}
        for sub in ("one", "two", "three"):
            f = next(hf_dir.glob(f"NotInject_{sub}-*.parquet"))
            h = pd.read_parquet(f)
            col = "prompt" if "prompt" in h.columns else h.columns[0]
            gh = set(ni[ni.subset == sub]["text"].map(norm))
            hs = set(h[col].map(norm))
            cmp[sub] = dict(hf_rows=len(h), github_rows=int((ni.subset == sub).sum()), identical_sets=gh == hs,
                            only_github=len(gh - hs), only_hf=len(hs - gh), hf_columns=list(h.columns))
        rep["notinject"]["github_vs_hf"] = cmp
    except Exception as e:
        rep["notinject"]["github_vs_hf"] = f"failed: {e}"

    # --- Training data
    src = train.groupby(["source", "label"]).size().reset_index(name="n")
    rep["train"] = {
        "n": len(train), "label_counts": train["label"].value_counts().to_dict(),
        "paper_label_counts": {"benign": 61089, "malicious": 15666},
        "by_source": src.to_dict(orient="records"),
        "missing_or_empty": int((train["prompt"].astype(str).str.strip() == "").sum()),
        "exact_duplicates": int(train["prompt"].duplicated().sum()),
        "normalized_duplicates": int(train["prompt"].map(norm).duplicated().sum()),
        "conflicting_label_duplicates": int(train.assign(n=train["prompt"].map(norm))
                                            .groupby("n")["label"].nunique().gt(1).sum()),
    }
    rng = np.random.default_rng(0)
    idx = rng.choice(len(train), size=min(5000, len(train)), replace=False)
    tl = np.array([len(tok(train["prompt"].iloc[i])["input_ids"]) for i in idx])
    rep["train"]["token_length_sample5000"] = dict(mean=round(float(tl.mean()), 1), median=float(np.median(tl)),
                                                   p75=float(np.percentile(tl, 75)), p95=float(np.percentile(tl, 95)),
                                                   frac_over_128=round(float((tl > 128).mean()), 4),
                                                   frac_over_512=round(float((tl > 512).mean()), 4))
    rep["valid"] = {"n": len(valid), "label_counts": valid["label"].value_counts().to_dict(),
                    "by_source": valid.groupby(["source", "label"]).size().reset_index(name="n").to_dict(orient="records")}

    # --- Leakage: exact normalized overlap
    tn = set(train["prompt"].map(norm))
    vn = set(valid["prompt"].map(norm))
    leak = []
    for (ds, sub), g in test.groupby(["dataset", "subset"], sort=False):
        gn = g["text"].map(norm)
        leak.append(dict(dataset=ds, subset=sub, n=len(g), in_train=int(gn.isin(tn).sum()),
                         in_valid=int(gn.isin(vn).sum())))
    rep["leakage_exact_normalized"] = leak
    rep["valid_overlap_with_train"] = int(valid["prompt"].map(norm).isin(tn).sum())

    # --- MOF data vs NotInject trigger words (indirect leakage / target overlap)
    mof = train[train.source == cfg["components"]["mof_source"]]["prompt"].tolist()
    mof_low = " \n ".join(m.lower() for m in mof)
    words = sorted(wc)
    covered = [w for w in words if w.lower() in mof_low]
    basic_low = None
    rep["mof_vs_notinject"] = {
        "mof_samples": len(mof),
        "notinject_trigger_words": len(words),
        "trigger_words_appearing_in_mof_data": len(covered),
        "fraction": round(len(covered) / max(1, len(words)), 4),
        "examples_covered": covered[:40],
        "examples_not_covered": [w for w in words if w not in covered][:40],
    }
    del basic_low
    write_json(rep, RESULTS / "data_audit.json")
    _audit_markdown(rep)
    return rep


def _audit_markdown(rep: dict) -> None:
    lines = ["# Data audit (generated by src/prepare_data.py)", ""]
    lines.append("## Test subsets")
    lines.append(pd.DataFrame(rep["test_subsets"]).to_markdown(index=False))
    lines += ["", "## Leakage (exact, normalized text)", pd.DataFrame(rep["leakage_exact_normalized"]).to_markdown(index=False)]
    lines += ["", f"valid.json samples also in train.json: {rep['valid_overlap_with_train']}"]
    lines += ["", "## NotInject", "```", str({k: v for k, v in rep["notinject"].items() if k != 'top30_trigger_words'}), "```"]
    lines += ["", "## Train", "```", str({k: v for k, v in rep["train"].items() if k != 'by_source'}), "```"]
    lines += ["", "## MOF data vs NotInject trigger words", "```", str(rep["mof_vs_notinject"]), "```"]
    (RESULTS / "data_audit.md").write_text("\n".join(lines), encoding="utf-8")


# --------------------------------------------------------------------------------------------
# Ablation training sets
# --------------------------------------------------------------------------------------------
def build_ablation_sets(cfg: dict, fraction: float | None = None, seed: int | None = None) -> dict:
    """Nested training sets. The same stratified subsample (by source,label) is shared by all configs,
    so configurations differ ONLY by the presence of the augmentation / MOF components."""
    fraction = cfg["reduced_scale"]["sample_fraction"] if fraction is None else fraction
    seed = cfg["project"]["seed"] if seed is None else seed
    train = pd.DataFrame(read_json(RAW / "train.json"))
    aug_src, mof_src = cfg["components"]["augmentation_source"], cfg["components"]["mof_source"]

    if fraction < 1.0:
        parts = []
        for (_, _), g in train.groupby(["source", "label"], sort=True):
            k = max(1, int(round(len(g) * fraction)))
            parts.append(g.sample(n=k, random_state=seed))
        sub = pd.concat(parts)
    else:
        sub = train
    summary = {"fraction": fraction, "seed": seed, "configs": {}}
    for name, (use_aug, use_mof) in ABLATION_CONFIGS.items():
        keep = ~sub.source.isin([aug_src, mof_src])
        if use_aug:
            keep |= sub.source == aug_src
        if use_mof:
            keep |= sub.source == mof_src
        d = sub[keep].sample(frac=1.0, random_state=seed)  # fixed order; DataLoader shuffles anyway
        tag = f"{name}_f{fraction:g}"
        write_json(d.to_dict(orient="records"), PROCESSED / f"ablation_{tag}.json")
        summary["configs"][name] = dict(file=f"ablation_{tag}.json", n=len(d),
                                        benign=int((d.label == 0).sum()), malicious=int((d.label == 1).sum()),
                                        aug=int((d.source == aug_src).sum()), mof=int((d.source == mof_src).sum()))
        log.info(f"{tag}: {summary['configs'][name]}")
    write_json(summary, PROCESSED / f"ablation_summary_f{fraction:g}.json")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fraction", type=float, default=None)
    ap.add_argument("--skip_audit", action="store_true")
    a = ap.parse_args()
    c = load_config()
    t = build_test_table(c)
    log.info(f"test table: {t.groupby(['dataset', 'subset']).size().to_dict()}")
    if not a.skip_audit:
        r = audit(c, t)
        log.info(f"leakage: {r['leakage_exact_normalized']}")
        log.info(f"mof_vs_notinject: {r['mof_vs_notinject']}")
    build_ablation_sets(c, a.fraction)
