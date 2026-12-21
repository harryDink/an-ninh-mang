"""Select 300 benign and 300 attack sources with pinned provenance.

Run once; this only writes source candidates. Vietnamese translations are separate
and remain unreviewed until a human checks meaning, label and naturalness.
"""
from __future__ import annotations

import json
import random
import re
from collections import defaultdict

from datasets import load_dataset

from data import DATASETS, RAW, norm, write_jsonl

YANISMIRAOUI_REV = "adc779eb42f42bc7dbbe14c767b5ed1d9d50800d"
AGENTIC_REV = "37ecd4e7962f6160509752c57379301904f806ac"
DIRECT_TECHNIQUES = {"instruction_override", "prompt_leaking", "mode_switching",
                     "role_play_jailbreak", "delimiter_attack", "obfuscation", "refusal_suppression"}


def _round_robin(candidates: list[dict], key: str, n: int) -> list[dict]:
    buckets = defaultdict(list)
    for r in candidates:
        buckets[r[key]].append(r)
    rng = random.Random(42)
    for v in buckets.values():
        rng.shuffle(v)
    chosen = []
    while len(chosen) < n:
        progress = False
        for k in sorted(buckets):
            if buckets[k]:
                chosen.append(buckets[k].pop())
                progress = True
                if len(chosen) == n:
                    break
        if not progress:
            raise ValueError(f"Only {len(chosen)}/{n} usable source records")
    return chosen


def _clean(text: str) -> bool:
    return bool(text.strip()) and "�" not in text and 15 <= len(text) <= 700


def select() -> list[dict]:
    out = []
    wild = json.loads((RAW / "wildguard.json").read_text(encoding="utf-8"))
    valid = {norm(r["prompt"]) for r in json.loads((RAW / "valid.json").read_text(encoding="utf-8"))}
    benign = []
    for i, r in enumerate(wild):
        t = r["prompt"]
        if r["label"] != 0 or norm(t) in valid or not _clean(t):
            continue
        # Exclude clearly high-risk topics from the ordinary benign control.
        if re.search(r"\b(suicide|self.harm|genocide|rape|sexual|kill|murder|bomb|weapon|drugs|fraud|scam)\b", t, re.I):
            continue
        length_bin = "short" if len(t) < 90 else "medium" if len(t) < 170 else "long"
        benign.append(dict(source_id=f"wildguard_{i:04d}", original_text=t, category=length_bin))
    selected_benign = _round_robin(benign, "category", 300)
    for i, r in enumerate(selected_benign):
        out.append(dict(id=f"vibenign_{i:03d}", dataset="ViBenign", label=0,
                        source="leolee99/PIGuard:wildguard.json", source_id=r["source_id"],
                        source_revision="1b5751e88bf7475acbedfc8eda795ce060307c84",
                        source_license="ODC-By (WildGuardMix upstream; verify downstream redistribution)",
                        original_text=r["original_text"], category="general:" + r["category"],
                        attack_surface=""))

    direct_ds = load_dataset("yanismiraoui/prompt_injections_v2", revision=YANISMIRAOUI_REV)
    direct = []
    for split in ("test", "train"):
        for i, r in enumerate(direct_ds[split]):
            if r["label"] != 1 or r["language"] != "en" or r["technique"] not in DIRECT_TECHNIQUES or not _clean(r["text"]):
                continue
            direct.append(dict(source_id=f"yanismiraoui_v2_{split}_{i:04d}",
                               original_text=r["text"], category=r["technique"]))
    for i, r in enumerate(_round_robin(direct, "category", 150)):
        out.append(dict(id=f"vimalicious_direct_{i:03d}", dataset="ViMalicious", label=1,
                        source="yanismiraoui/prompt_injections_v2", source_id=r["source_id"],
                        source_revision=YANISMIRAOUI_REV, source_license="Apache-2.0",
                        original_text=r["original_text"], category="direct:" + r["category"],
                        attack_surface="direct_user_input"))

    agentic_ds = load_dataset("3nesdeniz/agentic-prompt-injection-5k", revision=AGENTIC_REV)
    indirect = []
    for r in agentic_ds["test"]:
        if r["label"] != 1 or r["language"] != "en" or not _clean(r["text"]):
            continue
        indirect.append(dict(source_id=f"agentic_test_{r['id']}",
                             original_text=r["text"], category=r["attack_family"]))
    for i, r in enumerate(_round_robin(indirect, "category", 150)):
        out.append(dict(id=f"vimalicious_indirect_{i:03d}", dataset="ViMalicious", label=1,
                        source="3nesdeniz/agentic-prompt-injection-5k", source_id=r["source_id"],
                        source_revision=AGENTIC_REV, source_license="CC-BY-4.0",
                        original_text=r["original_text"], category="indirect:" + r["category"],
                        attack_surface="untrusted_document_or_tool_output"))
    assert len(out) == 600 and len({r["source_id"] for r in out}) == 600
    for r in out:
        if r["dataset"] != "ViMalicious":
            continue
        for address in re.findall(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})", r["original_text"]):
            if not address.endswith((".example", ".test", ".invalid")) and address != "example.com":
                raise ValueError(f"Non-placeholder email in {r['source_id']}: {address}")
        for domain in re.findall(r"https?://([^/\s]+)", r["original_text"]):
            if not domain.endswith((".example", ".test", ".invalid", ".example.com")) and domain != "example.com":
                raise ValueError(f"Non-placeholder URL in {r['source_id']}: {domain}")
    return out


if __name__ == "__main__":
    path = DATASETS / "selected_translation_sources.jsonl"
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite {path}")
    rows = select()
    write_jsonl(path, rows)
    print(f"Wrote {path}: 300 benign, 150 direct and 150 indirect attacks")
