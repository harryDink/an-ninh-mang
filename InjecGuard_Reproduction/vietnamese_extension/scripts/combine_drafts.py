"""Combine all four Vietnamese AI-draft sets and record a quality audit."""
from __future__ import annotations

import json
import argparse

from data import DATASETS, EXT, audit, read_jsonl, write_jsonl

FILES = ["vinotinject_parallel_aligned_draft.jsonl", "vinotinject_native_draft.jsonl",
         "vibenign_draft.jsonl", "vimalicious_repaired_draft.jsonl"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true", help="replace only a wholly unreviewed combined draft")
    args = parser.parse_args()
    out = DATASETS / "benchmark_ai_draft.jsonl"
    if out.exists():
        if not args.refresh or any(r.get("review_status") != "ai_draft" for r in read_jsonl(out)):
            raise FileExistsError(f"Refusing to overwrite {out}")
    rows = [r for filename in FILES for r in read_jsonl(DATASETS / filename)]
    counts = {name: sum(r["dataset"] == name for r in rows) for name in
              ("ViNotInject-Parallel", "ViNotInject-Native", "ViBenign", "ViMalicious")}
    expected = {"ViNotInject-Parallel": 339, "ViNotInject-Native": 339, "ViBenign": 300, "ViMalicious": 300}
    if counts != expected or len({r["id"] for r in rows}) != 1278:
        raise ValueError(f"Incomplete or duplicate draft: {counts}")
    write_jsonl(out, rows)
    report = audit(rows)
    report_path = EXT / "results" / "audit_benchmark_ai_draft.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out}: {counts}")
    print(f"Audit: {len(report['errors'])} checks to resolve, {report['near_duplicate_pairs']} near-duplicate candidate pairs")
    print(f"Human review required for all {len(rows)} rows before official evaluation")


if __name__ == "__main__":
    main()
