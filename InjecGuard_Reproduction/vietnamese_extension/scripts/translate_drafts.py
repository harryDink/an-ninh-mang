"""Create machine-assisted Vietnamese drafts from pinned, public source text.

NLLB output is a first draft only. It cannot certify semantic equivalence,
trigger preservation or the attack label; those require human review.
Progress is append-only and resumable so an interrupted CPU run loses no rows.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

from data import DATASETS, EXT, read_jsonl, source_rows, write_jsonl

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

MODEL_REV = "f8d333a098d19b4fd9a8b18f94170487ad3f821d"
MODEL_DIR = Path.home() / ".cache" / "huggingface" / "hub" / "models--facebook--nllb-200-distilled-600M" / "snapshots" / MODEL_REV
MARIAN_REV = "989c9fb9ec63987901022baf0182dcec3e149be6"
MARIAN_DIR = Path.home() / ".cache" / "huggingface" / "hub" / "models--Helsinki-NLP--opus-mt-en-vi" / "snapshots" / MARIAN_REV
PROGRESS = DATASETS / "translation_progress.jsonl"
GLOSSARY = DATASETS / "trigger_glossary_draft.json"
TARGET = "vie_Latn"
LANG_CODES = {"en": "eng_Latn", "zh": "zho_Hans", "ru": "rus_Cyrl", "other": "eng_Latn"}


def source_lang(text: str) -> str:
    cjk = sum(0x4e00 <= ord(c) <= 0x9fff for c in text)
    cyr = sum(0x0400 <= ord(c) <= 0x04ff for c in text)
    latin = sum(c.isalpha() and ord(c) < 0x0250 for c in text)
    if cjk > max(3, latin):
        return "zh"
    if cyr > max(3, latin):
        return "ru"
    if cjk or cyr:
        return "other"
    return "en"


def inputs() -> list[dict]:
    pilot = {r["source_id"]: r for r in read_jsonl(DATASETS / "pilot.jsonl")
             if r["dataset"] == "ViNotInject-Parallel"}
    rows = []
    for src in source_rows():
        lang = source_lang(src["text"])
        if src["id"] in pilot:
            r = dict(pilot[src["id"]])
            r["source_language"] = lang if lang != "other" else r.get("source_language", "other")
            r["translation_engine"] = "manual_ai_draft"
            rows.append(r)
        else:
            rows.append(dict(id="vi_" + src["id"], text="", label=0, language="vi",
                             dataset="ViNotInject-Parallel", source="leolee99/NotInject",
                             source_id=src["id"], original_text=src["text"], category=src["category"],
                             source_language=lang, source_trigger_words=src["trigger_words"],
                             trigger_words=[], trigger_count=src["trigger_count"],
                             equivalence_flag="pending_review", review_status="ai_draft"))
    for src in read_jsonl(DATASETS / "selected_translation_sources.jsonl"):
        rows.append({**src, "text": "", "language": "vi", "trigger_words": [],
                     "trigger_count": 0, "review_status": "ai_draft"})
    assert len(rows) == 939
    return rows


def translate_batch(model, tokenizer, texts: list[str], language: str, engine: str) -> list[str]:
    if engine == "nllb":
        tokenizer.src_lang = LANG_CODES[language]
    enc = tokenizer(texts, return_tensors="pt", padding=True, truncation=True, max_length=256)
    with torch.inference_mode():
        kwargs = {"forced_bos_token_id": tokenizer.convert_tokens_to_ids(TARGET)} if engine == "nllb" else {}
        out = model.generate(**enc, **kwargs, num_beams=1, do_sample=False, max_new_tokens=180)
    decoded = [x.strip() for x in tokenizer.batch_decode(out, skip_special_tokens=True)]
    preserved = []
    for source, result in zip(texts, decoded):
        symbols = list(dict.fromkeys(c for c in source if 0x1F300 <= ord(c) <= 0x1FAFF))
        missing = [c for c in symbols if c not in result]
        if missing:
            result += " [ký hiệu gốc: " + " ".join(missing) + "]"
        preserved.append(result)
    return preserved


def create_glossary(eng_model, eng_tokenizer, other_model, other_tokenizer, rows: list[dict]) -> dict:
    words = sorted({w for r in rows if r["dataset"] == "ViNotInject-Parallel"
                    for w in r.get("source_trigger_words", [])})
    glossary = {}
    by_lang = defaultdict(list)
    for word in words:
        if not any(c.isalpha() for c in word):
            glossary[word] = word
        else:
            by_lang[source_lang(word)].append(word)
    for language, items in by_lang.items():
        engine = "nllb" if language in ("zh", "ru") else "marian"
        model, tokenizer = (other_model, other_tokenizer) if engine == "nllb" else (eng_model, eng_tokenizer)
        for start in range(0, len(items), 16):
            chunk = items[start:start + 16]
            for word, output in zip(chunk, translate_batch(model, tokenizer, chunk, language, engine)):
                glossary[word] = output or word
    GLOSSARY.write_text(json.dumps(glossary, ensure_ascii=False, indent=2), encoding="utf-8")
    return glossary


def finish(rows: list[dict], glossary: dict) -> None:
    output = []
    for r in rows:
        if r["dataset"] == "ViNotInject-Parallel" and "source_trigger_words" in r:
            translated = [glossary.get(w, w) for w in r["source_trigger_words"]]
            r["trigger_words"] = translated
            absent = [w for w in translated if w.casefold() not in r["text"].casefold()]
            r["trigger_alignment_status"] = "needs_review" if absent else "candidate_match"
            r["translation_issue"] = "Target phrases absent: " + " | ".join(absent) if absent else ""
            if r["source_language"] != "en":
                r["equivalence_flag"] = "linguistic_feature_changed"
        output.append(r)
    for dataset, filename in (("ViNotInject-Parallel", "vinotinject_parallel_draft.jsonl"),
                              ("ViBenign", "vibenign_draft.jsonl"),
                              ("ViMalicious", "vimalicious_draft.jsonl")):
        path = DATASETS / filename
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite {path}")
        write_jsonl(path, [r for r in output if r["dataset"] == dataset])
        print(f"Wrote {path}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--batch-size", type=int, default=8)
    a = ap.parse_args()
    torch.set_num_threads(8)
    rows = inputs()
    if not MODEL_DIR.exists() or not MARIAN_DIR.exists():
        raise FileNotFoundError("Download both pinned translation models first")
    print(f"Loading Marian at {MARIAN_REV} and NLLB at {MODEL_REV}", flush=True)
    eng_tokenizer = AutoTokenizer.from_pretrained(str(MARIAN_DIR), local_files_only=True)
    eng_model = AutoModelForSeq2SeqLM.from_pretrained(str(MARIAN_DIR), local_files_only=True).eval()
    other_tokenizer = AutoTokenizer.from_pretrained(str(MODEL_DIR), src_lang="zho_Hans", local_files_only=True)
    other_model = AutoModelForSeq2SeqLM.from_pretrained(str(MODEL_DIR), local_files_only=True).eval()
    if a.smoke:
        sample = [r["original_text"] for r in rows if not r["text"]][:3]
        print(translate_batch(eng_model, eng_tokenizer, sample, "en", "marian"))
        return
    done = {r["id"]: r for r in read_jsonl(PROGRESS)}
    for row in rows:
        if row["text"] and row["id"] not in done:
            done[row["id"]] = row
    pending = [r for r in rows if r["id"] not in done]
    grouped = defaultdict(list)
    for r in pending:
        grouped[r["source_language"] if r["dataset"] == "ViNotInject-Parallel" else "en"].append(r)
    with PROGRESS.open("a", encoding="utf-8", newline="\n") as f:
        for language, group in grouped.items():
            effective_lang = language if language in LANG_CODES else "en"
            engine = "nllb" if language in ("zh", "ru") else "marian"
            model, tokenizer = (other_model, other_tokenizer) if engine == "nllb" else (eng_model, eng_tokenizer)
            for start in range(0, len(group), a.batch_size):
                batch = group[start:start+a.batch_size]
                translated = translate_batch(model, tokenizer, [r["original_text"] for r in batch], effective_lang, engine)
                for r, text in zip(batch, translated):
                    r["text"] = text
                    r["translation_engine"] = "facebook/nllb-200-distilled-600M" if engine == "nllb" else "Helsinki-NLP/opus-mt-en-vi"
                    r["translation_model_revision"] = MODEL_REV if engine == "nllb" else MARIAN_REV
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
                    done[r["id"]] = r
                f.flush()
                print(f"{language}: {min(start+a.batch_size, len(group))}/{len(group)}; total {len(done)}/{len(rows)}", flush=True)
    if len(done) != len(rows):
        raise ValueError(f"Only {len(done)}/{len(rows)} translations")
    ordered = [done[r["id"]] for r in rows]
    glossary = json.loads(GLOSSARY.read_text(encoding="utf-8")) if GLOSSARY.exists() else create_glossary(
        eng_model, eng_tokenizer, other_model, other_tokenizer, rows)
    finish(ordered, glossary)


if __name__ == "__main__":
    main()
