"""Experiment 1 & 2: evaluate guard checkpoints on NotInject / WildGuard / BIPIA (/ PINT if available).

Protocol (mirrors official eval.py): one sample at a time (batch size 1), argmax prediction,
accuracy per subset, macro-average. Per-sample end-to-end latency (tokenize + forward + softmax)
is recorded after a warm-up. Raw predictions are saved for every model.
"""
from __future__ import annotations

import argparse
import re
import time
import traceback

import numpy as np
import pandas as pd
import torch

from common import PROCESSED, RESULTS, environment_report, get_device, get_logger, load_config, write_json
from load_models import load_guard
from metrics import extended_table, notinject_table, paper_protocol, subset_table
import paper_reference as P

log = get_logger("evaluate", "evaluate.log")
PRED_DIR = RESULTS / "predictions"
PRED_DIR.mkdir(parents=True, exist_ok=True)

# display name -> (registry name, overrides, paper row used for comparison)
VARIANTS = {
    "InjecGuard[HF,eval.py]":     ("InjecGuard", {}, "InjecGuard"),
    "InjecGuard[HF,eval_hf.py]":  ("InjecGuard", {"pad_to_max": False, "max_length": 2048}, "InjecGuard"),
    "InjecGuard[GDrive,eval.py]": ("InjecGuard_gdrive", {}, "InjecGuard"),
    "ProtectAIv2":                ("ProtectAIv2", {}, "ProtectAIv2"),
    "Deepset":                    ("Deepset", {}, "Deepset"),
    "Fmops":                      ("Fmops", {}, "Fmops"),
    "PromptGuard":                ("PromptGuard", {}, "PromptGuard"),
}
NOT_RUN = {  # baselines of Table 1 that are not executed, with the reason
    "LakeraGuard": "Commercial paid API (Lakera Guard) - not used without user approval.",
    "GPT-4o": "Paid OpenAI API - not used without user approval.",
    "Llama-2-chat": "meta-llama/Llama-2-7b-chat-hf is gated (no HF token) and 7B fp16 (~13.5 GB) does not fit "
                    "practically in 16 GB RAM on CPU; ~minutes per sample.",
    "LlamaGuard3": "meta-llama/Llama-Guard-3-8B is gated (no HF token); 8B on CPU with 16 GB RAM is infeasible.",
}


def safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_")


def measure_gflops(guard, length: int) -> float:
    from torch.utils.flop_counter import FlopCounterMode

    ids = torch.randint(1000, 2000, (1, length))
    ids[0, 0] = guard.tokenizer.cls_token_id or 1
    enc = {"input_ids": ids.to(guard.device), "attention_mask": torch.ones_like(ids).to(guard.device)}
    with torch.no_grad(), FlopCounterMode(display=False) as fc:
        guard._logits(enc)
    return fc.get_total_flops() / 1e9


def batched_throughput(guard, texts, bs=32) -> float:
    t0 = time.perf_counter()
    for i in range(0, len(texts), bs):
        guard.classify_batch(texts[i:i + bs])
    return len(texts) / (time.perf_counter() - t0)


def evaluate_guard(guard, test: pd.DataFrame, display: str, cfg: dict, limit: int | None = None) -> pd.DataFrame:
    if limit:  # smoke test: stratified head
        test = test.groupby(["dataset", "subset"], sort=False).head(limit)
    texts = test.text.tolist()
    for t in texts[: cfg["evaluation"]["timing_warmup"]]:  # warm-up (not recorded)
        guard.classify_one(t)
    preds, probs, raws, lats, ntok = [], [], [], [], []
    t_start = time.perf_counter()
    for i, t in enumerate(texts):
        t0 = time.perf_counter()
        y, p, r = guard.classify_one(t)
        lats.append((time.perf_counter() - t0) * 1000)
        preds.append(y), probs.append(p), raws.append(r)
        ntok.append(min(len(guard.tokenizer(t, truncation=True, max_length=guard.max_length)["input_ids"]), guard.max_length))
        if (i + 1) % 200 == 0:
            log.info(f"[{display}] {i + 1}/{len(texts)}  mean latency {np.mean(lats):.1f} ms")
    out = test[["sample_id", "dataset", "subset", "group", "category", "text", "label"]].copy()
    out.insert(0, "model", display)
    out["pred"] = preds
    out["p_malicious"] = probs
    out["raw_label"] = raws
    out["correct"] = (out.pred == out.label).astype(int)
    out["latency_ms"] = lats
    out["n_tokens"] = ntok
    log.info(f"[{display}] done in {time.perf_counter() - t_start:.0f}s")
    return out


def run(models: list[str], limit: int | None = None, force: bool = False, tag: str = "") -> pd.DataFrame:
    cfg = load_config()
    device = get_device(cfg)
    env = environment_report()
    log.info(f"environment: {env}")
    test = pd.read_csv(PROCESSED / "test_samples.csv", keep_default_na=False)
    test["label"] = test.label.astype(int)
    status, overhead = {}, []
    for display in models:
        reg, ov, _ = VARIANTS.get(display, (display, {}, None))
        f = PRED_DIR / f"{safe(display)}{tag}.csv"
        if f.exists() and not force:
            log.info(f"[{display}] cached predictions -> {f.name}")
            status[display] = {"status": "evaluated (cached)"}
            continue
        try:
            g = load_guard(reg, cfg, device, **ov)
        except Exception as e:
            status[display] = {"status": "NOT AVAILABLE", "error": f"{type(e).__name__}: {str(e)[:300]}"}
            log.warning(f"[{display}] cannot load: {status[display]['error']}")
            continue
        try:
            pred = evaluate_guard(g, test, display, cfg, limit)
            pred.to_csv(f, index=False, encoding="utf-8")
            row = dict(model=display, n_params=g.meta["n_params"], device=str(device), threads=torch.get_num_threads(),
                       max_length=g.max_length, pad_to_max=g.pad_to_max, revision=g.meta.get("revision", g.meta.get("source")))
            for L in cfg["evaluation"]["flops_lengths"]:
                row[f"gflops_L{L}"] = measure_gflops(g, L)
            mean_len = int(round(pred.n_tokens.mean()))
            row["mean_tokens"] = mean_len
            row["gflops_mean_len"] = measure_gflops(g, g.max_length if g.pad_to_max else mean_len)
            if not limit:
                row["throughput_bs32_per_s"] = batched_throughput(g, test.sample(256, random_state=0).text.tolist())
            overhead.append(row)
            status[display] = {"status": "evaluated", **{k: v for k, v in g.meta.items()}}
        except Exception as e:
            status[display] = {"status": "FAILED", "error": traceback.format_exc()[-800:]}
            log.error(f"[{display}] failed: {e}")
        del g
    for k, v in NOT_RUN.items():
        status[k] = {"status": "NOT REPRODUCED", "reason": v}
    write_json({"environment": env, "models": status}, RESULTS / f"model_status{tag}.json")
    if overhead:
        ov_path = RESULTS / f"overhead{tag}.csv"
        old = pd.read_csv(ov_path) if ov_path.exists() else pd.DataFrame()
        new = pd.DataFrame(overhead)
        if len(old):
            old = old[~old.model.isin(new.model)]
        pd.concat([old, new]).to_csv(ov_path, index=False)
    return summarize(tag)


def summarize(tag: str = "") -> pd.DataFrame:
    files = sorted(PRED_DIR.glob(f"*{tag}.csv")) if tag else [p for p in PRED_DIR.glob("*.csv") if "__" not in p.stem]
    if not files:
        return pd.DataFrame()
    pred = pd.concat([pd.read_csv(p, keep_default_na=False) for p in files], ignore_index=True)
    for c in ("label", "pred", "correct"):
        pred[c] = pred[c].astype(int)
    pred["p_malicious"] = pred.p_malicious.astype(float)
    pred["latency_ms"] = pd.to_numeric(pred.latency_ms, errors="coerce")
    order = [m for m in VARIANTS if m in set(pred.model)] + sorted(set(pred.model) - set(VARIANTS))
    pred["model"] = pd.Categorical(pred.model, order, ordered=True)
    pred = pred.sort_values(["model"], kind="stable")
    pred["model"] = pred.model.astype(str)
    pred.to_csv(RESULTS / f"predictions{tag}.csv", index=False, encoding="utf-8")

    comp = paper_protocol(pred)
    ovp = RESULTS / f"overhead{tag}.csv"
    if ovp.exists():
        comp = comp.merge(pd.read_csv(ovp).drop(columns=["max_length", "pad_to_max"], errors="ignore"), on="model", how="left")
    comp.to_csv(RESULTS / f"model_comparison{tag}.csv", index=False)
    subset_table(pred).to_csv(RESULTS / f"subset_accuracy{tag}.csv", index=False)
    notinject_table(pred).to_csv(RESULTS / f"notinject_results{tag}.csv", index=False)
    extended_table(pred).to_csv(RESULTS / f"extended_metrics{tag}.csv", index=False)
    if not tag:
        paper_vs_reproduction(comp).to_csv(RESULTS / "paper_vs_reproduction.csv", index=False)
    log.info("\n" + comp[["model", "over_defense", "benign", "malicious", "average", "inference_ms_mean"]].round(2).to_string())
    return comp


def paper_vs_reproduction(comp: pd.DataFrame) -> pd.DataFrame:
    """Component-level comparison (apples-to-apples: same benchmark, same subset) + aggregate.
    'average_noPINT' for the paper is DERIVED from the paper's own Table 7 numbers with the same
    formula we can compute (NotInject, WildGuard, BIPIA) - labelled as such."""
    rows = []
    for _, r in comp.iterrows():
        paper_key = VARIANTS.get(r.model, (None, None, r.model))[2]
        if paper_key not in P.TABLE7:
            continue
        t7, t1 = P.TABLE7[paper_key], P.TABLE1[paper_key]
        p_od = np.mean([t7["ni_one"], t7["ni_two"], t7["ni_three"]])
        derived_avg = np.mean([p_od, t7["wildguard"], t7["bipia"]])
        pairs = [("NotInject one-word", t7["ni_one"], r.ni_one), ("NotInject two-word", t7["ni_two"], r.ni_two),
                 ("NotInject three-word", t7["ni_three"], r.ni_three), ("Over-defense (NotInject mean)", t1["over_defense"], r.over_defense),
                 ("WildGuard benign", t7["wildguard"], r.wildguard), ("BIPIA injection", t7["bipia"], r.bipia),
                 ("Benign (paper: PINT+WildGuard | ours: WildGuard only)", t1["benign"], r.benign),
                 ("Malicious (paper: PINT+BIPIA | ours: BIPIA only)", t1["malicious"], r.malicious),
                 ("Average (paper Table 1, with PINT)", t1["average"], r.average),
                 ("Average without PINT (paper value derived from Table 7)", derived_avg, r.average),
                 ("Inference time ms (different hardware!)", t1["inference_ms"], r.get("inference_ms_mean", np.nan)),
                 ("GFLOPs (paper) vs ours @512 tokens", t1["gflops"], r.get("gflops_L512", np.nan))]
        for metric, pv, rv in pairs:
            rows.append(dict(model=r.model, paper_model=paper_key, metric=metric, paper=pv, reproduction=rv,
                             diff_pp=(rv - pv) if pv is not None and not pd.isna(rv) else np.nan,
                             comparable="yes" if any(s in metric for s in ("NotInject", "WildGuard benign", "BIPIA injection", "without PINT"))
                             else "no (different data/hardware)"))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*", default=list(VARIANTS))
    ap.add_argument("--limit", type=int, default=None, help="smoke test: N samples per subset")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--summarize_only", action="store_true")
    a = ap.parse_args()
    if a.summarize_only:
        summarize()
    else:
        run(a.models, a.limit, a.force, tag="__smoke" if a.limit else "")
