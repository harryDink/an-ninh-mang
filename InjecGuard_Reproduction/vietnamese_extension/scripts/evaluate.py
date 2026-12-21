"""Run pinned guard models on Vietnamese drafts or the human-reviewed benchmark."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import torch

from data import EXT, ROOT, official_gate, read_jsonl, source_rows, write_jsonl

sys.path.insert(0, str(ROOT / "src"))
from common import get_device, load_config  # noqa: E402
from load_models import load_guard  # noqa: E402


def evaluation_rows(rows: list[dict]) -> list[dict]:
    paired = {r["source_id"]: r for r in source_rows()}
    out = list(rows)
    for row in rows:
        if row["dataset"] != "ViNotInject-Parallel":
            continue
        src = paired[row["source_id"]].copy()
        src["id"] = "en_" + src["id"]
        src["dataset"] = "NotInject-English-Paired"
        src["language"] = "source"
        src["source_language"] = row.get("source_language", "unreviewed")
        out.append(src)
    return out


def cached_english(name: str, rows: list[dict], guard_name: str) -> list[dict]:
    """Reuse exact NotInject source predictions already stored by this project."""
    if name == "InjecGuard":
        path = ROOT / "results" / "predictions" / "InjecGuard_HF_eval.py.csv"
        old_name = "InjecGuard[HF,eval.py]"
    elif name == "ProtectAIv2":
        path = ROOT / "results" / "predictions" / "ProtectAIv2.csv"
        old_name = "ProtectAIv2"
    elif name.startswith("local:"):
        path = ROOT / "results" / "ablation_predictions.csv"
        old_name = guard_name.replace("-best_model", "-best")
    else:
        raise ValueError(f"No pinned English prediction cache for {name}")
    wanted = {r["source_id"]: r for r in rows}
    found = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for rec in csv.DictReader(f):
            if rec["model"] != old_name or rec["dataset"] != "NotInject" or rec["sample_id"] not in wanted:
                continue
            source = wanted[rec["sample_id"]]
            if rec["text"] != source["text"] or int(rec["label"]) != source["label"]:
                raise ValueError(f"Cached English source mismatch: {rec['sample_id']}")
            found[rec["sample_id"]] = {**source, "model": guard_name, "pred": int(rec["pred"]),
                "p_malicious": float(rec["p_malicious"]), "raw_label": rec["raw_label"],
                "correct": int(rec["correct"]), "latency_ms": float(rec["latency_ms"]) if rec["latency_ms"] else None,
                "checkpoint": str(path), "reused_english_prediction": True}
    if len(found) != len(wanted):
        raise ValueError(f"English cache incomplete for {old_name}: {len(found)}/{len(wanted)}")
    return [found[r["source_id"]] for r in rows]


def run(input_path: Path, mode: str, models: list[str], include_ablation: bool,
        fast_batch_size: int = 1, reuse_english: bool = False) -> Path:
    rows = read_jsonl(input_path)
    if not rows:
        raise ValueError(f"No data in {input_path}")
    if mode == "official":
        official_gate(rows)
        if fast_batch_size != 1 or reuse_english:
            raise ValueError("Official evaluation requires fresh batch-1 predictions")
    else:
        if mode != "pilot":
            raise ValueError(mode)
    rows = evaluation_rows(rows)
    vi_rows = [r for r in rows if r["language"] == "vi"]
    en_rows = [r for r in rows if r["dataset"] == "NotInject-English-Paired"]
    config = json.loads((EXT / "configs" / "experiment.json").read_text(encoding="utf-8"))
    repro_cfg = load_config()
    device = get_device(repro_cfg)
    selected = list(models)
    if include_ablation:
        for name in config["ablation_checkpoints"]:
            path = ROOT / "checkpoints" / "ablation" / name / "best_model.pt"
            if path.exists():
                selected.append("local:" + str(path))
    digest = hashlib.sha256(input_path.read_bytes()).hexdigest()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    outdir = EXT / "results" / f"{mode}_{stamp}_{digest[:8]}"
    outdir.mkdir(parents=True, exist_ok=False)
    # The shared loader otherwise appends to the original reproduction log.
    model_log = sys.modules["load_models"].log
    for handler in list(model_log.handlers):
        if isinstance(handler, logging.FileHandler):
            model_log.removeHandler(handler)
            handler.close()
    model_log.addHandler(logging.FileHandler(outdir / "models.log", encoding="utf-8"))
    manifest = dict(mode=mode, input=str(input_path.resolve()), input_sha256=digest,
                    source_commit=config["source_commit"], model_requested=selected,
                    torch=torch.__version__, device=str(device), seed=config["seed"],
                    prediction_rule="argmax; malicious label(s) from pinned reproduction config",
                    max_length_and_padding="inherited unchanged from reproduction config",
                    fast_batch_size=fast_batch_size, reuse_english=reuse_english,
                    latency_sampling="all Vietnamese samples" if fast_batch_size == 1 else "100 seeded Vietnamese samples per model")
    (outdir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    for name in selected:
        print(f"Loading {name}", flush=True)
        try:
            guard = load_guard(name, repro_cfg, device)
        except Exception as e:
            (outdir / f"unavailable_{len(list(outdir.glob('unavailable_*'))):02d}.json").write_text(
                json.dumps({"model": name, "error": f"{type(e).__name__}: {e}"}, ensure_ascii=False, indent=2),
                encoding="utf-8")
            print(f"Unavailable: {name}: {e}", flush=True)
            continue
        eval_rows = vi_rows if reuse_english else rows
        used_batch1 = fast_batch_size == 1
        for row in eval_rows[:config["timing_warmup"]]:
            guard.classify_one(row["text"])
        pred = []
        if fast_batch_size > 1:
            for start in range(0, len(eval_rows), fast_batch_size):
                batch = eval_rows[start:start + fast_batch_size]
                outcomes = guard.classify_batch([r["text"] for r in batch])
                for row, (yhat, prob, raw) in zip(batch, outcomes):
                    pred.append({**row, "model": guard.name, "pred": yhat, "p_malicious": prob,
                                 "raw_label": raw, "correct": int(yhat == row["label"]),
                                 "latency_ms": None, "checkpoint": guard.meta.get("revision", guard.meta.get("source")),
                                 "max_length": guard.max_length, "pad_to_max": guard.pad_to_max})
                if (start + len(batch)) % 160 == 0:
                    print(f"{name}: {start + len(batch)}/{len(eval_rows)}", flush=True)
            rng = random.Random(config["seed"])
            indexes = rng.sample(range(len(eval_rows)), min(100, len(eval_rows)))
            mismatches = 0
            for i in indexes:
                start = time.perf_counter()
                yhat, prob, raw = guard.classify_one(eval_rows[i]["text"])
                pred[i]["latency_ms"] = (time.perf_counter() - start) * 1000
                mismatches += int(yhat != pred[i]["pred"])
            if mismatches:
                print(f"{name}: {mismatches} batch/single mismatches; falling back to batch 1", flush=True)
                used_batch1 = True
                pred = []
                for row in eval_rows:
                    start = time.perf_counter()
                    yhat, prob, raw = guard.classify_one(row["text"])
                    elapsed = (time.perf_counter() - start) * 1000
                    pred.append({**row, "model": guard.name, "pred": yhat, "p_malicious": prob,
                                 "raw_label": raw, "correct": int(yhat == row["label"]),
                                 "latency_ms": elapsed, "checkpoint": guard.meta.get("revision", guard.meta.get("source")),
                                 "max_length": guard.max_length, "pad_to_max": guard.pad_to_max})
            else:
                print(f"{name}: batch/single agreement {len(indexes)}/{len(indexes)}", flush=True)
        else:
            for i, row in enumerate(eval_rows):
                start = time.perf_counter()
                yhat, prob, raw = guard.classify_one(row["text"])
                elapsed = (time.perf_counter() - start) * 1000
                pred.append({**row, "model": guard.name, "pred": yhat, "p_malicious": prob,
                             "raw_label": raw, "correct": int(yhat == row["label"]),
                             "latency_ms": elapsed, "checkpoint": guard.meta.get("revision", guard.meta.get("source")),
                             "max_length": guard.max_length, "pad_to_max": guard.pad_to_max})
                if (i + 1) % 160 == 0:
                    print(f"{name}: {i + 1}/{len(eval_rows)}", flush=True)
        if reuse_english:
            pred.extend(cached_english(name, en_rows, guard.name))
        for row in pred:
            row["inference_method"] = "reused_english" if row.get("reused_english_prediction") else (
                "batch1" if used_batch1 else f"batch{fast_batch_size}_with_batch1_latency_sample")
        safe_name = guard.name.replace("/", "_").replace("\\", "_").replace(":", "_")
        write_jsonl(outdir / f"predictions_{safe_name}.jsonl", pred)
        del guard
    print(f"Saved {outdir}", flush=True)
    return outdir


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, default=EXT / "datasets" / "pilot.jsonl")
    ap.add_argument("--mode", choices=["pilot", "official"], default="pilot")
    ap.add_argument("--models", nargs="+", default=["InjecGuard", "ProtectAIv2"])
    ap.add_argument("--include-ablation", action="store_true")
    ap.add_argument("--fast-batch-size", type=int, default=1,
                    help="Exploratory draft only; calibrate latency and batch-1 agreement on 100 seeded samples")
    ap.add_argument("--reuse-english", action="store_true", help="Reuse prior pinned NotInject predictions (pilot only)")
    a = ap.parse_args()
    run(a.input, a.mode, a.models, a.include_ablation, a.fast_batch_size, a.reuse_english)


if __name__ == "__main__":
    main()
