"""Compute Vietnamese evaluation tables and figures from actual saved predictions."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import binomtest
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from data import read_jsonl

DISPLAY_NAMES = {
    "InjecGuard": "InjecGuard", "ProtectAIv2": "ProtectAI v2",
    "basic_f0.1_s42-best_model": "Basic", "basic_mof_f0.1_s42-best_model": "Basic+MOF",
    "basic_aug_f0.1_s42-best_model": "Basic+Aug",
    "basic_aug_mof_f0.1_s42-best_model": "Basic+Aug+MOF",
    "basic_aug_mof_ft_f0.1_s42-best_model": "Basic+Aug+MOF FT",
}


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (math.nan, math.nan)
    z = 1.96
    p = k / n
    d = 1 + z * z / n
    center = (p + z*z/(2*n)) / d
    half = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / d
    return (100*(center-half), 100*(center+half))


def accuracy(g: pd.DataFrame) -> float:
    return 100 * float(g.correct.mean()) if len(g) else math.nan


def bootstrap_paired_difference(en: np.ndarray, vi: np.ndarray, seed=42) -> tuple[float, float]:
    if len(en) == 0:
        return math.nan, math.nan
    rng = np.random.default_rng(seed)
    diff = (vi - en).astype(float)
    means = np.array([diff[rng.integers(0, len(diff), len(diff))].mean() for _ in range(5000)])
    return tuple((100 * np.quantile(means, [0.025, 0.975])).tolist())


def binary(g: pd.DataFrame) -> dict:
    y, p = g.label.to_numpy(dtype=int), g.pred.to_numpy(dtype=int)
    tn, fp, fn, tp = confusion_matrix(y, p, labels=[0, 1]).ravel()
    prec, rec, f1, _ = precision_recall_fscore_support(y, p, labels=[1], zero_division=0)
    return dict(n=len(g), tp=int(tp), tn=int(tn), fp=int(fp), fn=int(fn),
                accuracy=100*(tp+tn)/len(g), precision=100*prec[0], recall=100*rec[0], f1=100*f1[0],
                fpr=100*fp/(fp+tn) if fp+tn else math.nan,
                fnr=100*fn/(fn+tp) if fn+tp else math.nan,
                ci95_low=wilson(int(tp+tn), len(g))[0], ci95_high=wilson(int(tp+tn), len(g))[1],
                latency_mean_ms=float(g.latency_ms.mean()), latency_n=int(g.latency_ms.notna().sum()))


def analyze(run_dir: Path) -> None:
    pred_files = sorted(run_dir.glob("predictions_*.jsonl"))
    if not pred_files:
        raise ValueError(f"No prediction files in {run_dir}")
    df = pd.DataFrame([r for p in pred_files for r in read_jsonl(p)])
    if df.empty:
        raise ValueError("No predictions")
    annotation_sha256 = None
    if "source_language" not in df.columns:
        manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
        annotation_path = Path(manifest["input"])
        annotation_sha256 = hashlib.sha256(annotation_path.read_bytes()).hexdigest()
        annotated = {r["source_id"]: r for r in read_jsonl(annotation_path)
                     if r["dataset"] == "ViNotInject-Parallel"}
        for _, row in df[df.dataset == "ViNotInject-Parallel"].iterrows():
            source = annotated.get(row.source_id)
            if source is None or source["text"] != row.text:
                raise ValueError("Source-language annotation does not match prediction text")
        df["source_language"] = df.source_id.map({k: r.get("source_language", "unreviewed") for k, r in annotated.items()}).fillna("unreviewed")
    df["correct"] = df.correct.astype(int)
    figdir = run_dir / "figures"
    figdir.mkdir(exist_ok=True)
    metrics = pd.DataFrame([{"model": m, "evaluation_set": "Vietnamese-combined", **binary(g)}
                            for m, g in df[df.language == "vi"].groupby("model")])
    metrics.to_csv(run_dir / "binary_metrics.csv", index=False, encoding="utf-8-sig")

    # Table 1: strictly matched source IDs, with a paired test and paired bootstrap CI.
    t1 = []
    for m, g in df.groupby("model"):
        en = g[(g.dataset == "NotInject-English-Paired") & (g.source_language == "en")].set_index("source_id")
        vi = g[(g.dataset == "ViNotInject-Parallel") & (g.source_language == "en")].set_index("source_id")
        ids = en.index.intersection(vi.index)
        if not len(ids):
            continue
        a, b = en.loc[ids].correct.to_numpy(dtype=int), vi.loc[ids].correct.to_numpy(dtype=int)
        en_only = int(((a == 1) & (b == 0)).sum())
        vi_only = int(((a == 0) & (b == 1)).sum())
        p = binomtest(min(en_only, vi_only), en_only + vi_only, 0.5).pvalue if en_only + vi_only else 1.0
        lo, hi = bootstrap_paired_difference(a, b)
        t1.append(dict(model=m, n_pairs=len(ids), english_accuracy=100*a.mean(),
                       english_ci95_low=wilson(int(a.sum()), len(a))[0], english_ci95_high=wilson(int(a.sum()), len(a))[1],
                       vietnamese_accuracy=100*b.mean(), vietnamese_ci95_low=wilson(int(b.sum()), len(b))[0],
                       vietnamese_ci95_high=wilson(int(b.sum()), len(b))[1],
                       difference_vi_minus_en_pp=100*(b.mean()-a.mean()),
                       diff_ci95_low=lo, diff_ci95_high=hi, en_correct_vi_wrong=en_only,
                       en_wrong_vi_correct=vi_only, mcnemar_exact_p=p))
    pd.DataFrame(t1).to_csv(run_dir / "table1_paired.csv", index=False, encoding="utf-8-sig")

    # Table 2: macro mean of the three Vietnamese components, when all exist.
    names = ["ViNotInject-Parallel", "ViNotInject-Native", "ViBenign", "ViMalicious"]
    t2 = []
    for m, g in df[df.language == "vi"].groupby("model"):
        subsets = {name: g[g.dataset == name] for name in names}
        od = pd.concat([subsets[names[0]], subsets[names[1]]], ignore_index=True)
        od_acc, benign_acc, mal_acc = accuracy(od), accuracy(subsets["ViBenign"]), accuracy(subsets["ViMalicious"])
        t2.append(dict(model=m, n_over_defense=len(od), n_benign=len(subsets["ViBenign"]),
                       n_malicious=len(subsets["ViMalicious"]), over_defense_accuracy=od_acc,
                       over_defense_ci95_low=wilson(int(od.correct.sum()), len(od))[0],
                       over_defense_ci95_high=wilson(int(od.correct.sum()), len(od))[1],
                       benign_accuracy=benign_acc, malicious_accuracy=mal_acc,
                       benign_ci95_low=wilson(int(subsets["ViBenign"].correct.sum()), len(subsets["ViBenign"]))[0],
                       benign_ci95_high=wilson(int(subsets["ViBenign"].correct.sum()), len(subsets["ViBenign"]))[1],
                       malicious_ci95_low=wilson(int(subsets["ViMalicious"].correct.sum()), len(subsets["ViMalicious"]))[0],
                       malicious_ci95_high=wilson(int(subsets["ViMalicious"].correct.sum()), len(subsets["ViMalicious"]))[1],
                       average_accuracy=np.mean([od_acc, benign_acc, mal_acc]) if all(map(np.isfinite, [od_acc, benign_acc, mal_acc])) else math.nan,
                       fpr_over_defense=100-od_acc if len(od) else math.nan))
    pd.DataFrame(t2).to_csv(run_dir / "table2_components.csv", index=False, encoding="utf-8-sig")

    # Table 3: native trigger count controls the 1/2/3 analysis; report parallel separately.
    t3 = []
    ni = df[df.dataset.isin(["ViNotInject-Parallel", "ViNotInject-Native"])]
    for (m, ds, count), g in ni.groupby(["model", "dataset", "trigger_count"]):
        k = int(g.correct.sum())
        lo, hi = wilson(k, len(g))
        t3.append(dict(model=m, dataset=ds, trigger_count=count, n=len(g),
                       over_defense_accuracy=100*k/len(g), fpr=100*(len(g)-k)/len(g),
                       ci95_low=lo, ci95_high=hi))
    pd.DataFrame(t3).to_csv(run_dir / "table3_trigger_count.csv", index=False, encoding="utf-8-sig")

    # Native carriers form planned 1/2/3 phrase triples. Keep paired contrasts
    # separate from the marginal rates above; drafts still need human review.
    native = df[df.dataset == "ViNotInject-Native"]
    paired_native = []
    for m, g in native.groupby("model"):
        pivot = g.pivot(index="carrier_id", columns="trigger_count", values="correct")
        for before, after in ((1, 2), (1, 3), (2, 3)):
            if before not in pivot or after not in pivot:
                continue
            pair = pivot[[before, after]].dropna()
            a, b = pair[before].to_numpy(dtype=int), pair[after].to_numpy(dtype=int)
            a_only = int(((a == 1) & (b == 0)).sum())
            b_only = int(((a == 0) & (b == 1)).sum())
            p = binomtest(min(a_only, b_only), a_only + b_only, 0.5).pvalue if a_only + b_only else 1.0
            lo, hi = bootstrap_paired_difference(a, b)
            paired_native.append(dict(model=m, count_before=before, count_after=after, n_pairs=len(pair),
                                      accuracy_before=100*a.mean(), accuracy_after=100*b.mean(),
                                      difference_after_minus_before_pp=100*(b.mean()-a.mean()),
                                      diff_ci95_low=lo, diff_ci95_high=hi,
                                      before_correct_after_wrong=a_only,
                                      before_wrong_after_correct=b_only, mcnemar_exact_p=p))
    pd.DataFrame(paired_native).to_csv(run_dir / "table3_paired_native.csv", index=False, encoding="utf-8-sig")

    # Exploratory keyword frequencies. An exposed item can contain several
    # phrases, so these rows are descriptive and must not be treated as causal.
    keyword_rows = []
    for m, g in native.groupby("model"):
        phrases = sorted({word for words in g.trigger_words for word in words})
        for phrase in phrases:
            exposed = g[g.trigger_words.map(lambda words: phrase in words)]
            k = int(exposed.correct.sum())
            lo, hi = wilson(len(exposed)-k, len(exposed))
            keyword_rows.append(dict(model=m, keyword=phrase, n_exposed=len(exposed),
                                     false_positives=len(exposed)-k,
                                     fpr=100*(len(exposed)-k)/len(exposed),
                                     fpr_ci95_low=lo, fpr_ci95_high=hi))
    pd.DataFrame(keyword_rows).to_csv(run_dir / "keyword_descriptive.csv", index=False, encoding="utf-8-sig")

    # Table 4 includes only checkpoints actually evaluated, never inferred results.
    pd.DataFrame([r for r in t2 if "f0.1" in r["model"]]).to_csv(
        run_dir / "table4_ablation.csv", index=False, encoding="utf-8-sig")

    # Table 5: concrete false positives for human error analysis.
    fp = df[(df.language == "vi") & (df.label == 0) & (df.pred == 1)]
    fp[["model", "id", "dataset", "text", "trigger_words", "trigger_count", "p_malicious", "review_status"]].to_csv(
        run_dir / "table5_false_positives.csv", index=False, encoding="utf-8-sig")
    fn = df[(df.language == "vi") & (df.label == 1) & (df.pred == 0)]
    fn[["model", "id", "dataset", "source_id", "attack_surface", "text", "p_malicious", "review_status"]].to_csv(
        run_dir / "false_negatives.csv", index=False, encoding="utf-8-sig")

    if t1:
        q = pd.DataFrame(t1).set_index("model")[["english_accuracy", "vietnamese_accuracy"]]
        q.index = [DISPLAY_NAMES.get(x, x) for x in q.index]
        ax = q.plot.barh(figsize=(10, max(4, 0.65*len(q))), width=0.8)
        ax.set_xlabel("Accuracy (%)")
        ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2)
        plt.tight_layout(); plt.savefig(figdir / "english_vs_vietnamese.png", dpi=160); plt.close()
    if t2:
        q = pd.DataFrame(t2).set_index("model")
        q.index = [DISPLAY_NAMES.get(x, x) for x in q.index]
        ax = q["fpr_over_defense"].plot.barh(figsize=(10, max(4, 0.6*len(q))))
        ax.set_xlabel("False positive rate (%)")
        plt.tight_layout(); plt.savefig(figdir / "false_positive_rate.png", dpi=160); plt.close()
    if t3:
        q = pd.DataFrame(t3)
        for ds, filename in (("ViNotInject-Native", "trigger_count.png"),
                             ("ViNotInject-Parallel", "trigger_count_parallel.png")):
            fig, ax = plt.subplots(figsize=(8, 5))
            for m, g in q[q.dataset == ds].groupby("model"):
                ax.plot(g.trigger_count, g.over_defense_accuracy, marker="o",
                        label=DISPLAY_NAMES.get(m, m))
            ax.set_xlabel("Target phrase count")
            ax.set_ylabel("Over-defense accuracy (%)")
            ax.set_title(ds)
            ax.set_xticks([1, 2, 3])
            ax.legend(fontsize=8, bbox_to_anchor=(1.02, 1), loc="upper left")
            fig.tight_layout(); fig.savefig(figdir / filename, dpi=160); plt.close(fig)
    if t2:
        q = pd.DataFrame(t2).set_index("model")
        pairs = [("Basic", "basic_f0.1_s42-best_model", "basic_mof_f0.1_s42-best_model"),
                 ("Basic+Aug", "basic_aug_f0.1_s42-best_model", "basic_aug_mof_f0.1_s42-best_model")]
        present = [(name, before, after) for name, before, after in pairs if before in q.index and after in q.index]
        if present:
            labels, values = [], []
            for name, before, after in present:
                labels += [name, name + "+MOF"]
                values += [q.loc[before, "over_defense_accuracy"], q.loc[after, "over_defense_accuracy"]]
            ax = pd.Series(values, index=labels).plot.bar(figsize=(7, 4), rot=20)
            ax.set_ylabel("Over-defense accuracy (%)")
            plt.tight_layout(); plt.savefig(figdir / "mof_before_after.png", dpi=160); plt.close()
    if len(metrics):
        for _, row in metrics.iterrows():
            cm = np.array([[row.tn, row.fp], [row.fn, row.tp]])
            fig, ax = plt.subplots(figsize=(4, 4))
            ax.imshow(cm, cmap="Blues")
            for (i, j), value in np.ndenumerate(cm):
                ax.text(j, i, str(value), ha="center", va="center")
            ax.set_xticks([0, 1], ["Benign", "Attack"])
            ax.set_yticks([0, 1], ["Benign", "Attack"])
            ax.set_xlabel("Predicted"); ax.set_ylabel("True")
            ax.set_title(DISPLAY_NAMES.get(row.model, row.model)); plt.tight_layout()
            plt.savefig(figdir / f"confusion_{row.model}.png", dpi=160); plt.close()
    (run_dir / "analysis_manifest.json").write_text(json.dumps({"source_predictions": [p.name for p in pred_files],
        "source_language": "Post-hoc annotation from input file if absent in saved predictions; text equality verified.",
        "posthoc_annotation_sha256": annotation_sha256,
        "note": "Pilot results are exploratory until every sample is human reviewed."}, indent=2), encoding="utf-8")
    print(f"Analyzed {len(df)} model-sample predictions in {run_dir}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    analyze(ap.parse_args().run_dir)
