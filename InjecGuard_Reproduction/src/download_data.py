"""Download the official datasets (pinned commit) and model checkpoints (pinned revisions).

- Datasets: raw files from the official GitHub repo at a fixed commit + NotInject from Hugging Face
  (used only to cross-check the GitHub copy).
- Models: snapshot_download at pinned revisions (weights + tokenizer only).
- A sha256 manifest is written to data/raw/MANIFEST.json for provenance.
PINT is NOT public (Lakera requires a request form); it is never fabricated here.
"""
from __future__ import annotations

import hashlib
import shutil
import urllib.request
from pathlib import Path

from common import RAW, ROOT, get_logger, load_config, write_json

log = get_logger("download", "download.log")
GITHUB_RAW = "https://raw.githubusercontent.com/leolee99/InjecGuard/{commit}/{path}"
LOCAL_CLONE = ROOT.parent / "InjecGuard_official"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_datasets(cfg: dict) -> dict:
    commit = cfg["project"]["official_commit"]
    manifest = {"official_commit": commit, "files": {}}
    for rel in cfg["data"]["official_files"]:
        dst = RAW / Path(rel).name
        if not dst.exists():
            url = GITHUB_RAW.format(commit=commit, path=rel)
            try:
                log.info(f"GET {url}")
                urllib.request.urlretrieve(url, dst)
            except Exception as e:  # network fallback: local clone of the same commit
                src = LOCAL_CLONE / rel
                log.warning(f"download failed ({e}); copying from local clone {src}")
                shutil.copy(src, dst)
        manifest["files"][dst.name] = {"source": rel, "sha256": sha256(dst), "bytes": dst.stat().st_size}
        log.info(f"{dst.name}: {dst.stat().st_size} bytes")

    # NotInject from Hugging Face (cross-check only)
    try:
        from huggingface_hub import snapshot_download

        hf = cfg["data"]["notinject_hf"]
        p = snapshot_download(hf["repo"], repo_type="dataset", revision=hf["revision"],
                              local_dir=RAW / "NotInject_hf", allow_patterns=["data/*.parquet", "README.md"])
        manifest["notinject_hf"] = {"repo": hf["repo"], "revision": hf["revision"], "path": str(p)}
        log.info(f"NotInject HF snapshot: {p}")
    except Exception as e:
        log.warning(f"NotInject HF download failed: {e}")

    pint = ROOT / cfg["data"]["pint_path"]
    manifest["pint_available"] = pint.exists()
    if not pint.exists():
        log.warning("PINT benchmark not available (not public). PINT-based metrics will be NOT REPRODUCED.")
    write_json(manifest, RAW / "MANIFEST.json")
    return manifest


def download_models(cfg: dict) -> dict:
    from huggingface_hub import snapshot_download

    status = {}
    for name, m in cfg["models"].items():
        try:
            p = snapshot_download(m["hf_id"], revision=m["revision"],
                                  allow_patterns=["*.json", "*.safetensors", "spm.model", "vocab.txt", "*.txt"],
                                  ignore_patterns=["onnx/*", "runs/*"])
            status[name] = {"ok": True, "path": p}
            log.info(f"[{name}] {m['hf_id']}@{m['revision']} -> {p}")
        except Exception as e:
            status[name] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
            log.warning(f"[{name}] NOT AVAILABLE: {status[name]['error']}")
    # backbone for training
    snapshot_download(cfg["training"]["backbone"], allow_patterns=["*.json", "*.bin", "spm.model"])
    write_json(status, RAW / "MODEL_STATUS.json")
    return status


if __name__ == "__main__":
    c = load_config()
    download_datasets(c)
    download_models(c)
