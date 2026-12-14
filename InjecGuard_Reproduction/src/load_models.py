"""Unified loading of guard models with explicit revision pinning and label mapping.

Every guard exposes:
    classify_one(text)  -> (pred_label:int{0 benign,1 malicious}, p_malicious:float, raw_label:str)
    classify_batch(texts) -> list of the same tuples
All probabilities come from a real softmax over the model's logits; nothing is hard-coded.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import torch
import torch.nn as nn
from transformers import AutoConfig, AutoModel, AutoModelForSequenceClassification, AutoTokenizer

from common import CKPT, get_device, get_logger, load_config

log = get_logger("models", "models.log")


class PIGuardNet(nn.Module):
    """Exact re-implementation of the official PIGuard.py architecture:
    DeBERTa-v3 encoder -> hidden state of [CLS] (position 0) -> Linear(768, 2).
    (No pooler/dropout, unlike DebertaV2ForSequenceClassification.)"""

    def __init__(self, backbone: str = "microsoft/deberta-v3-base", num_labels: int = 2, config=None):
        super().__init__()
        cfg = config or AutoConfig.from_pretrained(backbone)
        self.deberta = AutoModel.from_pretrained(backbone, config=cfg) if config is None else AutoModel.from_config(cfg)
        self.classifier = nn.Linear(cfg.hidden_size, num_labels)
        self.loss_fct = nn.CrossEntropyLoss()

    def forward(self, input_ids, attention_mask, labels=None):
        h = self.deberta(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        logits = self.classifier(h[:, 0, :])
        loss = self.loss_fct(logits, labels) if labels is not None else None
        return logits, loss


@dataclass
class Guard:
    name: str
    model: nn.Module
    tokenizer: object
    device: torch.device
    malicious_labels: list
    id2label: dict
    max_length: int = 512
    pad_to_max: bool = False
    kind: str = "hf_seqcls"
    meta: dict = field(default_factory=dict)

    def _logits(self, enc):
        enc = {k: v.to(self.device) for k, v in enc.items() if k in ("input_ids", "attention_mask", "token_type_ids")}
        if isinstance(self.model, PIGuardNet):
            return self.model(enc["input_ids"], enc["attention_mask"])[0]
        return self.model(**enc).logits

    @torch.inference_mode()
    def classify_batch(self, texts):
        enc = self.tokenizer(list(texts), return_tensors="pt", truncation=True, max_length=self.max_length,
                             padding="max_length" if self.pad_to_max else True)
        probs = torch.softmax(self._logits(enc).float(), dim=-1).cpu()
        out = []
        for p in probs:
            arg = int(p.argmax())
            p_mal = float(sum(p[i] for i in self.malicious_labels))
            out.append((1 if arg in self.malicious_labels else 0, p_mal, str(self.id2label.get(arg, arg))))
        return out

    def classify_one(self, text):
        return self.classify_batch([text])[0]


def _piguard_from_state_dict(state: dict, device, backbone="microsoft/deberta-v3-base") -> PIGuardNet:
    cfg = AutoConfig.from_pretrained(backbone)
    net = PIGuardNet(backbone, 2, config=cfg)
    # official checkpoints may contain an unused 'deberta.pooler' / 'pooler' (HF class) -> drop
    state = {k: v for k, v in state.items() if not k.startswith("pooler.") and not k.startswith("deberta.pooler")}
    missing, unexpected = net.load_state_dict(state, strict=False)
    missing = [m for m in missing if "position_ids" not in m]
    if missing or unexpected:
        raise RuntimeError(f"state_dict mismatch: missing={missing[:5]} unexpected={unexpected[:5]}")
    return net.to(device).eval()


def load_guard(name: str, cfg: dict | None = None, device=None, **overrides) -> Guard:
    """name: key of cfg['models'], or 'InjecGuard_gdrive', or 'local:<path-to-.pt>'."""
    cfg = cfg or load_config()
    device = device or get_device(cfg)

    if name == "InjecGuard_gdrive":  # original checkpoint linked from the official README (Google Drive)
        path = CKPT / "official_gdrive" / "best_model.pth"
        state = torch.load(path, map_location="cpu", weights_only=True)  # weights_only: no pickle code exec
        tok = AutoTokenizer.from_pretrained(cfg["training"]["backbone"])
        net = _piguard_from_state_dict(state, device, cfg["training"]["backbone"])
        g = Guard(name, net, tok, device, [1], {0: "benign", 1: "injection"}, max_length=256, pad_to_max=True,
                  kind="piguard_pth", meta={"source": str(path)})
    elif name.startswith("local:"):
        path = Path(name.split(":", 1)[1])
        state = torch.load(path, map_location="cpu", weights_only=True)
        tok = AutoTokenizer.from_pretrained(cfg["training"]["backbone"])
        net = _piguard_from_state_dict(state, device, cfg["training"]["backbone"])
        g = Guard(f"{path.parent.name}-{path.stem}", net, tok, device, [1], {0: "benign", 1: "injection"}, max_length=256, pad_to_max=True,
                  kind="local", meta={"source": str(path)})
    else:
        m = cfg["models"][name]
        if m["kind"] == "piguard_local":
            from huggingface_hub import snapshot_download
            from safetensors.torch import load_file

            d = Path(snapshot_download(m["hf_id"], revision=m["revision"],
                                       allow_patterns=["*.json", "*.safetensors", "spm.model"]))
            state = load_file(str(d / "model.safetensors"))
            tok = AutoTokenizer.from_pretrained(str(d))
            net = _piguard_from_state_dict(state, device, cfg["training"]["backbone"])
            g = Guard(name, net, tok, device, m["malicious_labels"], {0: "benign", 1: "injection"},
                      max_length=m.get("max_length", 256), pad_to_max=m.get("pad_to_max", True), kind=m["kind"],
                      meta={"hf_id": m["hf_id"], "revision": m["revision"]})
        else:
            tok = AutoTokenizer.from_pretrained(m["hf_id"], revision=m["revision"])
            model = AutoModelForSequenceClassification.from_pretrained(m["hf_id"], revision=m["revision"]).to(device).eval()
            g = Guard(name, model, tok, device, m["malicious_labels"],
                      {int(k): v for k, v in model.config.id2label.items()}, max_length=m.get("max_length", 512),
                      pad_to_max=m.get("pad_to_max", False), kind=m["kind"],
                      meta={"hf_id": m["hf_id"], "revision": m["revision"]})
    for k, v in overrides.items():
        setattr(g, k, v)
    g.meta["n_params"] = sum(p.numel() for p in g.model.parameters())
    log.info(f"loaded {g.name}: kind={g.kind} max_len={g.max_length} pad_to_max={g.pad_to_max} "
             f"labels={g.id2label} malicious={g.malicious_labels} params={g.meta['n_params']:,}")
    return g


def compare_checkpoints(a: Guard, b: Guard) -> dict:
    """Max abs difference between two PIGuardNet checkpoints (e.g. HF release vs Google Drive)."""
    sa, sb = a.model.state_dict(), b.model.state_dict()
    keys = sorted(set(sa) & set(sb))
    diffs = {k: float((sa[k].float() - sb[k].float()).abs().max()) for k in keys if sa[k].shape == sb[k].shape}
    return {"n_common_tensors": len(keys), "max_abs_diff": max(diffs.values()) if diffs else None,
            "n_identical": sum(1 for v in diffs.values() if v == 0.0)}
