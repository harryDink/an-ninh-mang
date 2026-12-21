"""Export a source-aligned queue for checking Vietnamese translation drafts."""
from __future__ import annotations

import csv
from pathlib import Path

from data import DATASETS, read_jsonl, source_rows


def main() -> None:
    out = DATASETS / "parallel_translation_worklist.csv"
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="replace the generated worklist")
    a = ap.parse_args()
    if out.exists() and not a.refresh:
        raise FileExistsError(f"Refusing to overwrite {out}")
    draft_path = DATASETS / "vinotinject_parallel_aligned_draft.jsonl"
    if not draft_path.exists():
        draft_path = DATASETS / "pilot.jsonl"
    drafts = {r["source_id"]: r for r in read_jsonl(draft_path)
              if r["dataset"] == "ViNotInject-Parallel"}
    fields = ["source_id", "source_text", "source_category", "source_trigger_words",
              "source_trigger_count", "source_language", "draft_vi", "vi_trigger_words",
              "trigger_alignment_status", "equivalence_flag", "review_status", "review_note"]
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for source in source_rows():
            draft = drafts.get(source["id"], {})
            writer.writerow({"source_id": source["id"], "source_text": source["text"],
                "source_category": source["category"],
                "source_trigger_words": "|".join(source["trigger_words"]),
                "source_trigger_count": source["trigger_count"],
                "source_language": draft.get("source_language", "unreviewed"),
                "draft_vi": draft.get("text", ""),
                "vi_trigger_words": "|".join(draft.get("trigger_words", [])),
                "trigger_alignment_status": draft.get("trigger_alignment_status", ""),
                "equivalence_flag": draft.get("equivalence_flag", ""),
                "review_status": draft.get("review_status", "pending_translation"),
                "review_note": ""})
    print(f"Wrote {out}: 339 source rows, {len(drafts)} drafts")


if __name__ == "__main__":
    main()
