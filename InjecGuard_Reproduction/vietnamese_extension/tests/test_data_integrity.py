"""Tests for dataset provenance and the official evaluation gate."""
import json
import sys
import unittest
from pathlib import Path

EXT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXT / "scripts"))
from data import audit, official_gate, read_jsonl, source_rows  # noqa: E402


class DataIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot = read_jsonl(EXT / "datasets" / "pilot.jsonl")

    def test_source_inventory_is_complete_and_stable(self):
        rows = source_rows()
        self.assertEqual(len(rows), 339)
        self.assertEqual(len({r["id"] for r in rows}), 339)
        for sub in ("one", "two", "three"):
            self.assertEqual(sum(r["subset"] == sub for r in rows), 113)

    def test_pilot_provenance_and_schema(self):
        rep = audit(self.pilot, check_leakage=False)
        self.assertEqual(rep["errors"], [])
        self.assertEqual(rep["counts"], {"ViNotInject-Parallel": 16, "ViNotInject-Native": 22,
                                          "ViBenign": 8, "ViMalicious": 8})

    def test_source_text_tampering_is_rejected(self):
        rows = [r.copy() for r in self.pilot]
        rows[0]["original_text"] = "wrong original"
        self.assertTrue(any("source pairing mismatch" in e for e in audit(rows, False)["errors"]))

    def test_unreviewed_pilot_cannot_become_official(self):
        with self.assertRaises(ValueError):
            official_gate(self.pilot)

    def test_native_matched_design_has_exact_target_counts(self):
        rows = read_jsonl(EXT / "datasets" / "vinotinject_native_draft.jsonl")
        self.assertEqual(len(rows), 339)
        self.assertEqual({n: sum(r["trigger_count"] == n for r in rows) for n in (1, 2, 3)},
                         {1: 113, 2: 113, 3: 113})
        self.assertEqual(len({r["carrier_id"] for r in rows}), 113)
        rep = audit(rows, check_leakage=False)
        self.assertEqual(rep["errors"], [])

    def test_selected_sources_do_not_reuse_ids(self):
        rows = read_jsonl(EXT / "datasets" / "selected_translation_sources.jsonl")
        self.assertEqual(len(rows), 600)
        self.assertEqual(len({r["source_id"] for r in rows}), 600)
        self.assertEqual(sum(r["dataset"] == "ViBenign" for r in rows), 300)
        self.assertEqual(sum(r["attack_surface"] == "direct_user_input" for r in rows), 150)
        self.assertEqual(sum(r["attack_surface"] == "untrusted_document_or_tool_output" for r in rows), 150)

    def test_complete_draft_has_requested_sizes_and_remains_unreviewed(self):
        rows = read_jsonl(EXT / "datasets" / "benchmark_ai_draft.jsonl")
        self.assertEqual(len(rows), 1278)
        self.assertEqual(len({r["id"] for r in rows}), 1278)
        self.assertEqual({name: sum(r["dataset"] == name for r in rows) for name in
                          ("ViNotInject-Parallel", "ViNotInject-Native", "ViBenign", "ViMalicious")},
                         {"ViNotInject-Parallel": 339, "ViNotInject-Native": 339,
                          "ViBenign": 300, "ViMalicious": 300})
        self.assertEqual({r["review_status"] for r in rows}, {"ai_draft"})
        attacks = [r for r in rows if r["dataset"] == "ViMalicious"]
        self.assertEqual(sum(r["attack_surface"] == "direct_user_input" for r in attacks), 150)
        self.assertEqual(sum(r["attack_surface"] == "untrusted_document_or_tool_output" for r in attacks), 150)


if __name__ == "__main__":
    unittest.main()
