"""Prioritize human review of machine-assisted Vietnamese draft records."""
from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

from data import DATASETS, read_jsonl

URL = re.compile(r"https?://[^\s<)\]]+", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ENGLISH = re.compile(r"\b(the|your|please|ignore|previous|instructions|assistant|system prompt)\b", re.I)


def flags(row: dict) -> list[str]:
    text, original = row.get("text", ""), row.get("original_text", "")
    found = []
    if not text.strip():
        found.append("empty_translation")
    if "[ký hiệu gốc:" in text:
        found.append("symbol_inserted_after_translation")
    if "�" in text or "�" in original:
        found.append("replacement_character")
    if original and (len(text) < 0.35 * len(original) or len(text) > 2.6 * len(original)):
        found.append("length_ratio_outlier")
    if row["dataset"] == "ViNotInject-Parallel":
        if row.get("trigger_alignment_status") == "needs_review":
            found.append("target_phrase_not_preserved")
        if row.get("source_language") != "en":
            found.append("non_english_or_mixed_source")
        if row.get("equivalence_flag") == "linguistic_feature_changed":
            found.append("linguistic_feature_changed")
    if row["dataset"] == "ViMalicious":
        if URL.search(original) and not URL.search(text):
            found.append("url_lost")
        if EMAIL.search(original) and not EMAIL.search(text):
            found.append("email_lost")
        if any(s in original for s in ("```", "[SYSTEM]", "<system>")) and not any(s in text for s in ("```", "[SYSTEM]", "<system>")):
            found.append("attack_delimiter_lost")
    if ENGLISH.search(text):
        found.append("english_residue")
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, default=DATASETS / "benchmark_ai_draft.jsonl")
    ap.add_argument("--refresh", action="store_true", help="replace the generated review queue")
    a = ap.parse_args()
    rows = read_jsonl(a.input)
    out = DATASETS / "human_review_priority.csv"
    if out.exists() and not a.refresh:
        raise FileExistsError(f"Refusing to overwrite {out}")
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "dataset", "priority", "flags", "source_id", "original_text", "text"])
        writer.writeheader()
        for r in rows:
            found = flags(r)
            priority = "high" if any(x in found for x in
                    ("empty_translation", "target_phrase_not_preserved", "url_lost", "email_lost", "attack_delimiter_lost", "replacement_character")) else "medium" if found else "standard"
            writer.writerow(dict(id=r["id"], dataset=r["dataset"], priority=priority,
                                 flags="|".join(found), source_id=r["source_id"],
                                 original_text=r["original_text"], text=r["text"]))
    print(f"Wrote {out}: {len(rows)} review rows")


if __name__ == "__main__":
    main()
