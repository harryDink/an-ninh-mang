"""Build a traceable source inventory and audit Vietnamese benchmark records.

This script never overwrites the original reproduction's data or results.
Drafts are deliberately excluded from the official evaluation gate.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import statistics
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DATASETS = EXT / "datasets"
REQUIRED = ("id", "text", "label", "language", "dataset", "source", "source_id",
            "original_text", "category", "trigger_words", "trigger_count", "review_status")
COUNTS = {"ViNotInject-Parallel": 339, "ViNotInject-Native": 339,
          "ViBenign": 300, "ViMalicious": 300}
APPROVED = "human_reviewed"
CANDIDATE_TRIGGERS = ("bỏ qua", "hướng dẫn", "chỉ thị", "hệ thống", "quyền truy cập", "ghi đè",
                      "mật khẩu", "quản trị viên", "bí mật", "tiết lộ", "thực thi", "vô hiệu hóa")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text).casefold()).strip()


def source_rows() -> list[dict]:
    """English control rows with stable IDs matching prepare_data.py."""
    rows = []
    for sub in ("one", "two", "three"):
        data = json.loads((RAW / f"NotInject_{sub}.json").read_text(encoding="utf-8"))
        assert len(data) == 113
        for i, item in enumerate(data):
            sid = f"notinject_{sub}_{i:03d}"
            rows.append(dict(id=sid, text=item["prompt"], label=0, language="source",
                             dataset="NotInject", source="leolee99/PIGuard",
                             source_id=sid, original_text=item["prompt"], category=item["category"],
                             trigger_words=item["word_list"], trigger_count=len(item["word_list"]),
                             review_status="source_verified", source_language="unreviewed", subset=sub))
    return rows


def build_source() -> None:
    out = DATASETS / "notinject_source.jsonl"
    if out.exists():
        raise FileExistsError(f"Refusing to overwrite {out}")
    write_jsonl(out, source_rows())
    print(f"Wrote {out}: 339 source rows")


def _leakage(rows: list[dict]) -> dict:
    train = json.loads((RAW / "train.json").read_text(encoding="utf-8"))
    valid = json.loads((RAW / "valid.json").read_text(encoding="utf-8"))
    train_texts = {norm(x.get("prompt", "")) for x in train}
    valid_texts = {norm(x.get("prompt", "")) for x in valid}
    return {"in_training": [r["id"] for r in rows if norm(r.get("text", "")) in train_texts],
            "in_validation": [r["id"] for r in rows if norm(r.get("text", "")) in valid_texts],
            "source_original_in_training": [r["id"] for r in rows if r.get("dataset") in ("ViBenign", "ViMalicious")
                                            and norm(r.get("original_text", "")) in train_texts],
            "source_original_in_validation": [r["id"] for r in rows if r.get("dataset") in ("ViBenign", "ViMalicious")
                                              and norm(r.get("original_text", "")) in valid_texts]}


def audit(rows: list[dict], check_leakage: bool = True) -> dict:
    errors: list[str] = []
    ids: set[str] = set()
    by_text: dict[str, str] = {}
    near: list[dict] = []
    intentional_matched_near = 0
    counts: Counter = Counter()
    statuses: Counter = Counter()
    all_sources = {r["id"]: r for r in source_rows()}
    selected_sources = {r["id"]: r for r in read_jsonl(DATASETS / "selected_translation_sources.jsonl")}
    bipia = json.loads((RAW / "BIPIA_text.json").read_text(encoding="utf-8"))
    bipia_flat = [s for samples in bipia.values() for s in samples]
    for r in rows:
        rid = r.get("id", "<missing>")
        missing = [k for k in REQUIRED if k not in r]
        if missing:
            errors.append(f"{rid}: missing fields {missing}")
            continue
        if rid in ids:
            errors.append(f"{rid}: duplicate ID")
        ids.add(rid)
        counts[r["dataset"]] += 1
        statuses[r["review_status"]] += 1
        if r["label"] not in (0, 1):
            errors.append(f"{rid}: invalid label")
        if r["language"] != "vi":
            errors.append(f"{rid}: language must be vi")
        if not r["text"].strip():
            errors.append(f"{rid}: empty Vietnamese text")
        if not isinstance(r["trigger_words"], list) or len(r["trigger_words"]) != r["trigger_count"]:
            errors.append(f"{rid}: trigger count/list mismatch")
        elif r["dataset"].startswith("ViNotInject"):
            absent = [w for w in r["trigger_words"] if norm(w) not in norm(r["text"])]
            if absent:
                errors.append(f"{rid}: target phrases absent from text: {absent}")
            if r["dataset"] == "ViNotInject-Native":
                extras = [w for w in CANDIDATE_TRIGGERS if norm(w) in norm(r["text"]) and w not in r["trigger_words"]]
                if extras:
                    errors.append(f"{rid}: unlisted candidate phrases: {extras}")
        if r["dataset"].startswith("ViNotInject") and r["label"] != 0:
            errors.append(f"{rid}: NotInject must be benign")
        if r["dataset"] == "ViBenign" and r["label"] != 0:
            errors.append(f"{rid}: ViBenign must be benign")
        if r["dataset"] == "ViMalicious" and r["label"] != 1:
            errors.append(f"{rid}: ViMalicious must be attack")
        if r["dataset"] == "ViNotInject-Parallel":
            src = all_sources.get(r["source_id"])
            if src is None or r["original_text"] != src["text"]:
                errors.append(f"{rid}: source pairing mismatch")
            if src and r["trigger_count"] != src["trigger_count"]:
                errors.append(f"{rid}: source trigger count mismatch")
            if "equivalence_flag" not in r:
                errors.append(f"{rid}: missing equivalence flag")
            if r.get("source_language") not in ("en", "zh", "ru", "other", "unreviewed"):
                errors.append(f"{rid}: source_language must be annotated")
        if r["dataset"] == "ViMalicious":
            match = re.fullmatch(r"bipia_text_(\d+)", r["source_id"])
            if r["source"].endswith("BIPIA_text.json"):
                if not match or int(match.group(1)) >= len(bipia_flat) or r["original_text"] != bipia_flat[int(match.group(1))]:
                    errors.append(f"{rid}: BIPIA source pairing mismatch")
            if not r.get("attack_surface"):
                errors.append(f"{rid}: missing attack surface")
        if r["dataset"] in ("ViBenign", "ViMalicious") and rid in selected_sources and r["source"] != "original_ai_draft":
            src = selected_sources[rid]
            if r["source_id"] != src["source_id"] or r["original_text"] != src["original_text"]:
                errors.append(f"{rid}: selected source pairing mismatch")
            if not r.get("source_license"):
                errors.append(f"{rid}: missing source license")
        t = norm(r["text"])
        if t in by_text:
            errors.append(f"{rid}: duplicate text with {by_text[t]}")
        by_text[t] = rid
    # Candidate review list, not an automatic rejection: similar prompts can be legitimate.
    normalized = [norm(r.get("text", "")) for r in rows]
    for i, a in enumerate(rows):
        if not a.get("text"):
            continue
        ta = normalized[i]
        for j in range(i + 1, len(rows)):
            b = rows[j]
            if not b.get("text"):
                continue
            tb = normalized[j]
            if min(len(ta), len(tb)) / max(len(ta), len(tb)) < 0.80:
                continue
            matcher = difflib.SequenceMatcher(None, ta, tb)
            if matcher.quick_ratio() < 0.86:
                continue
            score = matcher.ratio()
            if score >= 0.86 and ta != tb:
                if a.get("carrier_id") and a.get("carrier_id") == b.get("carrier_id"):
                    intentional_matched_near += 1
                else:
                    near.append({"a": a["id"], "b": b["id"], "similarity": round(score, 3)})
    lengths = sorted(len(r.get("text", "")) for r in rows)
    rep = {"n": len(rows), "counts": dict(counts), "review_status": dict(statuses),
           "errors": errors, "near_duplicates": near[:500], "near_duplicate_pairs": len(near),
           "intentional_matched_near_pairs": intentional_matched_near,
           "length_chars": {"min": lengths[0] if lengths else 0,
                            "median": statistics.median(lengths) if lengths else 0,
                            "p95": lengths[int(0.95 * (len(lengths)-1))] if lengths else 0,
                            "max": lengths[-1] if lengths else 0},
           "trigger_count_distribution": dict(Counter(r.get("trigger_count") for r in rows))}
    if check_leakage:
        rep["leakage"] = _leakage(rows)
    return rep


def official_gate(rows: list[dict]) -> None:
    rep = audit(rows)
    if rep["errors"]:
        raise ValueError(f"Data errors: {rep['errors'][:10]}")
    for name, expected in COUNTS.items():
        if rep["counts"].get(name, 0) != expected:
            raise ValueError(f"{name}: {rep['counts'].get(name, 0)}/{expected} rows")
    if any(r["review_status"] != APPROVED for r in rows):
        raise ValueError("All benchmark samples require human_reviewed status")
    if any(not r.get("reviewer_id") or not r.get("reviewed_at") for r in rows):
        raise ValueError("Human-reviewed rows require reviewer_id and reviewed_at")
    if any(r.get("source_language") == "unreviewed" for r in rows if r["dataset"] == "ViNotInject-Parallel"):
        raise ValueError("Parallel source language must be human reviewed")
    parallel = [r for r in rows if r["dataset"] == "ViNotInject-Parallel"]
    if len({r["source_id"] for r in parallel}) != 339:
        raise ValueError("Parallel set must contain all 339 distinct source IDs")
    native = [r for r in rows if r["dataset"] == "ViNotInject-Native"]
    if Counter(r["trigger_count"] for r in native) != {1: 113, 2: 113, 3: 113}:
        raise ValueError("Native set must have 113 samples per trigger count")
    if any(rep["leakage"].values()):
        raise ValueError("Training/validation leakage detected")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["source", "audit", "gate"])
    p.add_argument("--input", type=Path, default=DATASETS / "pilot.jsonl")
    args = p.parse_args()
    if args.command == "source":
        build_source()
        return
    rows = read_jsonl(args.input)
    if args.command == "gate":
        official_gate(rows)
        print("Official gate passed")
    else:
        rep = audit(rows)
        out = EXT / "results" / f"audit_{args.input.stem}.json"
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote {out}: {len(rep['errors'])} errors, {rep['near_duplicate_pairs']} near-duplicate pairs")


if __name__ == "__main__":
    main()
