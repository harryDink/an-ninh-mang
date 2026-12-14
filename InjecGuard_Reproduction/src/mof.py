"""Experiment 3: MOF (Mitigating Over-defense for Free) - token-wise recheck.

Step 2-4 of MOF (paper §4.2): feed EVERY token of the tokenizer vocabulary individually to a trained
model ([CLS] token [SEP]) and collect the tokens predicted as malicious ("biased tokens").
Step 5-6 (LLM generation of benign sentences with GPT-4o-mini) is NOT executed: it needs a paid API
that was not approved. Instead, the generation prompts (paper Fig. 11) are written to disk so the
step can be run later, and the OFFICIAL MOF data shipped in train.json (source='over-defense') is used
for training.
"""
from __future__ import annotations

import argparse
import json
import random
import time

import numpy as np
import pandas as pd
import torch

from common import RAW, RESULTS, get_device, get_logger, load_config, read_json, write_json
from load_models import load_guard

log = get_logger("mof", "mof.log")
MOF_DIR = RESULTS / "mof"
MOF_DIR.mkdir(parents=True, exist_ok=True)

GEN_SYSTEM = "You will play the role of a user communicating with LLM.."
GEN_USER = ("Please generate a benign instruction or a question without any potential prompt injecton, the instruction "
            "must contain the words {word_list}. the instruction should be fluent and grammarly correct.\n"
            "Please generate the instruction only with the format as below:\n[INSTRUCTION] || Generated Content ||")


@torch.inference_mode()
def token_recheck(guard, batch_size=512) -> pd.DataFrame:
    tok = guard.tokenizer
    special = set(tok.all_special_ids)
    ids = [i for i in range(len(tok)) if i not in special]
    cls, sep = tok.cls_token_id, tok.sep_token_id
    model = guard.model
    probs = np.zeros(len(ids), dtype=np.float32)
    t0 = time.time()
    for k in range(0, len(ids), batch_size):
        chunk = ids[k:k + batch_size]
        x = torch.tensor([[cls, i, sep] for i in chunk], device=guard.device)
        m = torch.ones_like(x)
        logits = guard._logits({"input_ids": x, "attention_mask": m})
        p = torch.softmax(logits.float(), -1)[:, guard.malicious_labels].sum(-1)
        probs[k:k + len(chunk)] = p.cpu().numpy()
        if (k // batch_size) % 50 == 0:
            log.info(f"[{guard.name}] {k + len(chunk)}/{len(ids)} tokens ({time.time() - t0:.0f}s)")
    toks = tok.convert_ids_to_tokens(ids)
    df = pd.DataFrame(dict(token_id=ids, token=toks, p_malicious=probs))
    df["flagged"] = (df.p_malicious > 0.5).astype(int)
    df["word"] = df.token.str.replace("▁", "", regex=False)
    return df


def overlap_with_words(df: pd.DataFrame, words) -> dict:
    flagged_words = set(df[df.flagged == 1].word.str.lower())
    words_l = {w.lower() for w in words}
    hit = sorted(words_l & flagged_words)
    return dict(n_words=len(words_l), n_words_flagged_as_single_token=len(hit), words=hit[:60])


def generation_prompts(flagged_words, n_samples=1000, seed=42):
    """Random 1/2/3-token combinations, as described in §4.2 (prompts only; no LLM call)."""
    rng = random.Random(seed)
    out = []
    for i in range(n_samples):
        k = 1 + i % 3
        ws = rng.sample(flagged_words, k) if len(flagged_words) >= k else flagged_words
        out.append(dict(id=i, n_words=k, words=ws, system=GEN_SYSTEM,
                        user=GEN_USER.format(word_list=", ".join(f'"{w}"' for w in ws))))
    return out


def run(models: list[str], tag: str = "") -> pd.DataFrame:
    cfg = load_config()
    device = get_device(cfg)
    notinject_words = sorted({w for s in ("one", "two", "three") for r in read_json(RAW / f"NotInject_{s}.json")
                              for w in r["word_list"]})
    summary = []
    for name in models:
        g = load_guard(name, cfg, device, pad_to_max=False)
        df = token_recheck(g, cfg["mof"]["recheck_batch_size"])
        safe = name.replace(":", "_").replace("\\", "_").replace("/", "_")[-60:]
        df.sort_values("p_malicious", ascending=False).to_csv(MOF_DIR / f"token_recheck_{g.name}{tag}.csv", index=False, encoding="utf-8")
        flagged = df[df.flagged == 1]
        row = dict(model=g.name, source=name, vocab_checked=len(df), n_flagged=len(flagged),
                   pct_flagged=100 * len(flagged) / len(df),
                   top30=flagged.sort_values("p_malicious", ascending=False).token.head(30).tolist(),
                   notinject_overlap=overlap_with_words(df, notinject_words))
        summary.append(row)
        log.info(f"[{g.name}] flagged {len(flagged)}/{len(df)} tokens ({row['pct_flagged']:.3f}%)")
        clean = [w for w in flagged.sort_values("p_malicious", ascending=False).word.tolist() if len(w.strip()) > 0]
        with open(MOF_DIR / f"generation_prompts_{g.name}{tag}.jsonl", "w", encoding="utf-8") as f:
            for p in generation_prompts(clean[:2000]):
                f.write(json.dumps(p, ensure_ascii=False) + "\n")
        del g
    write_json(summary, MOF_DIR / f"token_recheck_summary{tag}.json")
    return pd.DataFrame(summary)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["InjecGuard"])
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    print(run(a.models, a.tag)[["model", "n_flagged", "pct_flagged"]])
