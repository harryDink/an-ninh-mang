"""Experiment 4: Table-2 ablation (Reduced-scale Replication on CPU).

Configurations (identical subsample of the basic data, identical seed & hyper-parameters; they differ
ONLY in which official components of train.json are included):
  basic              : basic sources only (no 'LLM Augmented set', no 'over-defense')
  basic_aug          : + data-centric augmentation ('LLM Augmented set')
  basic_mof          : + MOF data ('over-defense'), trained from the pre-trained backbone
  basic_aug_mof      : + both, trained from the pre-trained backbone  (= InjecGuard recipe)
  basic_aug_mof_ft   : MOF with fine-tuning = start from the basic_aug model and train on basic+aug+MOF
Each run is evaluated twice: best-on-valid checkpoint (official selection, valid.json overlaps the test
benchmarks) and last checkpoint (no test-derived selection).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from common import CKPT, PROCESSED, RESULTS, get_device, get_logger, load_config, read_json
from load_models import load_guard
from metrics import notinject_table, paper_protocol, subset_table
import paper_reference as P
import prepare_data
import train as T

log = get_logger("ablation", "ablation.log")
ABL_CKPT = CKPT / "ablation"
ABL_PRED = RESULTS / "ablation_predictions"
ABL_PRED.mkdir(parents=True, exist_ok=True)
ORDER = ["basic", "basic_aug", "basic_mof", "basic_aug_mof", "basic_aug_mof_ft"]


def run_dir(config, fraction, seed):
    return ABL_CKPT / f"{config}_f{fraction:g}_s{seed}"


def train_config(config: str, fraction: float, seed: int, extra: list[str] | None = None):
    out = run_dir(config, fraction, seed)
    if (out / "last_model.pt").exists():
        log.info(f"[{out.name}] already trained - skip")
        return out
    data_cfg = "basic_aug_mof" if config == "basic_aug_mof_ft" else config
    f = PROCESSED / f"ablation_{data_cfg}_f{fraction:g}.json"
    if not f.exists():
        prepare_data.build_ablation_sets(load_config(), fraction)
    argv = ["--train_file", str(f), "--out_dir", str(out), "--seed", str(seed)] + (extra or [])
    if config == "basic_aug_mof_ft":
        init = run_dir("basic_aug", fraction, seed) / "best_model.pt"
        if not init.exists():
            raise FileNotFoundError(f"fine-tuning needs {init}; train basic_aug first")
        argv += ["--init_from", str(init)]
    log.info(f"[{out.name}] train {argv}")
    T.train(T.build_parser().parse_args(argv))
    return out


def eval_checkpoint(ckpt: Path, label: str, batch_size: int = 32) -> pd.DataFrame:
    """Official eval.py protocol (truncate+pad to 256), batched (no latency measured here)."""
    f = ABL_PRED / f"{label}.csv"
    if f.exists():
        return pd.read_csv(f, keep_default_na=False)
    cfg = load_config()
    g = load_guard(f"local:{ckpt}", cfg, get_device(cfg))
    test = pd.read_csv(PROCESSED / "test_samples.csv", keep_default_na=False)
    test["label"] = test.label.astype(int)
    res = []
    for i in range(0, len(test), batch_size):
        res += g.classify_batch(test.text.iloc[i:i + batch_size].tolist())
    out = test[["sample_id", "dataset", "subset", "group", "category", "text", "label"]].copy()
    out.insert(0, "model", label)
    out["pred"] = [r[0] for r in res]
    out["p_malicious"] = [r[1] for r in res]
    out["raw_label"] = [r[2] for r in res]
    out["correct"] = (out.pred == out.label).astype(int)
    out["latency_ms"] = float("nan")
    out.to_csv(f, index=False, encoding="utf-8")
    log.info(f"[{label}] evaluated")
    return out


def run(configs, fraction, seeds, extra=None, train_only=False):
    for seed in seeds:
        for c in configs:
            out = train_config(c, fraction, seed, extra)
            if train_only:
                continue
            best = eval_checkpoint(out / "best_model.pt", f"{out.name}-best")
            meta = read_json(out / "meta.json")
            if meta["best_valid"]["step"] == meta["total_optimizer_steps"]:
                # best checkpoint == final weights (saved at the same step): reuse predictions
                last = best.assign(model=f"{out.name}-last")
                last.to_csv(ABL_PRED / f"{out.name}-last.csv", index=False, encoding="utf-8")
                log.info(f"[{out.name}] best == last (step {meta['best_valid']['step']}), predictions reused")
            else:
                eval_checkpoint(out / "last_model.pt", f"{out.name}-last")
    return summarize()


def summarize() -> pd.DataFrame:
    files = sorted(ABL_PRED.glob("*.csv"))
    if not files:
        return pd.DataFrame()
    pred = pd.concat([pd.read_csv(p, keep_default_na=False) for p in files], ignore_index=True)
    for c in ("label", "pred", "correct"):
        pred[c] = pred[c].astype(int)
    pred["p_malicious"] = pred.p_malicious.astype(float)
    pred["latency_ms"] = pd.to_numeric(pred.latency_ms, errors="coerce")
    pred.to_csv(RESULTS / "ablation_predictions.csv", index=False, encoding="utf-8")
    comp = paper_protocol(pred)
    parts = comp.model.str.extract(r"^(?P<config>.+)_f(?P<fraction>[0-9.]+)_s(?P<seed>\d+)-(?P<checkpoint>best|last)$")
    comp = pd.concat([parts, comp], axis=1)
    rows = []
    for _, r in comp.iterrows():
        meta_f = run_dir(r.config, float(r.fraction), int(r.seed)) / "meta.json"
        meta = read_json(meta_f) if meta_f.exists() else {}
        p2 = P.TABLE2.get(r.config, {})
        rows.append(dict(r.to_dict(), train_minutes=meta.get("train_time_min"), n_train=meta.get("n_train"),
                         best_valid_step=meta.get("best_valid", {}).get("step"),
                         best_valid_acc=meta.get("best_valid", {}).get("total_acc"),
                         paper_over_defense=p2.get("over_defense"), paper_benign=p2.get("benign"),
                         paper_malicious=p2.get("malicious"), paper_average=p2.get("average")))
    df = pd.DataFrame(rows)
    df["config"] = pd.Categorical(df.config, ORDER, ordered=True)
    df = df.sort_values(["fraction", "checkpoint", "config", "seed"]).reset_index(drop=True)
    df.to_csv(RESULTS / "ablation_results.csv", index=False)
    notinject_table(pred).to_csv(RESULTS / "ablation_notinject.csv", index=False)
    subset_table(pred).to_csv(RESULTS / "ablation_subset_accuracy.csv", index=False)
    # mean ± std across seeds (if several)
    agg = (df.groupby(["fraction", "checkpoint", "config"], observed=True)[["over_defense", "benign", "malicious", "average"]]
           .agg(["mean", "std", "count"]))
    agg.columns = ["_".join(c) for c in agg.columns]
    agg.reset_index().to_csv(RESULTS / "ablation_results_mean_std.csv", index=False)
    log.info("\n" + df[["config", "seed", "checkpoint", "over_defense", "benign", "malicious", "average"]].round(2).to_string())
    return df


if __name__ == "__main__":
    cfg = load_config()
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", nargs="+", default=ORDER)
    ap.add_argument("--fraction", type=float, default=cfg["reduced_scale"]["sample_fraction"])
    ap.add_argument("--seeds", nargs="+", type=int, default=cfg["reduced_scale"]["seeds"])
    ap.add_argument("--train_only", action="store_true")
    ap.add_argument("--summarize_only", action="store_true")
    a, extra = ap.parse_known_args()
    if a.summarize_only:
        summarize()
    else:
        run(a.configs, a.fraction, a.seeds, extra, a.train_only)
