"""Chạy phần còn lại của thí nghiệm trên bất kỳ máy nào (Windows/Linux/macOS, CPU hoặc GPU NVIDIA).

Thay thế run_remaining.ps1. Mỗi bước tự bỏ qua nếu kết quả đã có, nên có thể chạy lại sau khi bị ngắt.

Ví dụ
  python run_remaining.py                          # seed 43, reduced-scale (10%, 1 epoch) -> có mean ± std với seed 42
  python run_remaining.py --seeds 43 44            # thêm 2 seed
  python run_remaining.py --full-scale --seeds 42  # GPU: 100% dữ liệu, đúng siêu tham số bài báo (3 epoch, len 512)
  python run_remaining.py --mof                    # thêm token-wise recheck cho checkpoint mới (~25 phút/mô hình trên CPU)
  python run_remaining.py --dry-run                # chỉ in kế hoạch, không chạy

Sau khi chạy xong, file results_bundle_<máy>_<thời gian>.zip (results/ + logs/) được tạo ở thư mục dự án:
mang file đó về máy gốc và giải nén đè lên thư mục InjecGuard_Reproduction.
"""
from __future__ import annotations

import argparse
import os
import platform
import sys
import time
import zipfile
from pathlib import Path

os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
os.environ.setdefault("PYTHONWARNINGS", "ignore")
import warnings  # noqa: E402

warnings.filterwarnings("ignore")

ROOT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from common import CKPT, LOGS, PROCESSED, RAW, RESULTS, environment_report, get_logger, load_config, read_json, write_json  # noqa: E402

log = get_logger("run_remaining", "run_remaining.log")

PAPER_TRAINING_EXTRA = [  # configs/experiment.yaml -> training (Paper §5.1 / params.py)
    "--epochs", "3", "--max_length", "512", "--warmup_steps", "100", "--eval_every", "200",
    "--no-group_by_length", "--pad_to_max",
]


def step(name: str):
    log.info("=" * 70)
    log.info(f"STEP: {name}")
    log.info("=" * 70)


def ensure_data(cfg: dict, dry: bool):
    need_dl = not (RAW / "train.json").exists() or not (RAW / "NotInject_one.json").exists()
    need_table = not (PROCESSED / "test_samples.csv").exists()
    if need_dl:
        step("download datasets + models (cần Internet)")
        if not dry:
            import download_data
            download_data.download_datasets(cfg)
            download_data.download_models(cfg)
    if need_table or need_dl:
        step("prepare test table + data audit")
        if not dry:
            import prepare_data
            t = prepare_data.build_test_table(cfg)
            prepare_data.audit(cfg, t)
    if not need_dl and not need_table:
        log.info("data đã có - bỏ qua tải/chuẩn bị")


def ablation_seeds_present(fraction: float) -> list[int]:
    import re
    seeds = set()
    for p in (RESULTS / "ablation_predictions").glob(f"*_f{fraction:g}_s*-best.csv"):
        m = re.search(r"_s(\d+)-best\.csv$", p.name)
        if m:
            seeds.add(int(m.group(1)))
    return sorted(seeds)


def run_mof_merged(models: list[str]):
    """mof.run ghi đè token_recheck_summary.json -> gộp với kết quả cũ theo tên mô hình."""
    import mof
    f = RESULTS / "mof" / "token_recheck_summary.json"
    old = read_json(f) if f.exists() else []
    mof.run(models)
    new = read_json(f)
    names = {r["model"] for r in new}
    write_json([r for r in old if r["model"] not in names] + new, f)


def bundle() -> Path:
    stamp = time.strftime("%Y%m%d_%H%M")
    out = ROOT_DIR / f"results_bundle_{platform.node() or 'host'}_{stamp}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for folder in (RESULTS, LOGS):
            for p in folder.rglob("*"):
                if p.is_file() and "__smoke" not in p.name:
                    z.write(p, p.relative_to(ROOT_DIR))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", nargs="+", type=int, default=[43])
    ap.add_argument("--fraction", type=float, default=None, help="mặc định 0.1 (reduced-scale) hoặc 1.0 với --full-scale")
    ap.add_argument("--full-scale", action="store_true",
                    help="đúng siêu tham số bài báo: 3 epoch, max_len 512, warmup 100, pad 512 (nên có GPU >= 12 GB)")
    ap.add_argument("--micro-batch", type=int, default=None,
                    help="micro-batch; grad_accum = 32 / micro-batch để giữ effective batch 32 (mặc định: 16 reduced, 8 full)")
    ap.add_argument("--configs", nargs="+", default=None, help="mặc định: cả 5 cấu hình Table 2")
    ap.add_argument("--mof", action="store_true", help="chạy token-wise recheck cho các checkpoint mới")
    ap.add_argument("--skip-ablation", action="store_true")
    ap.add_argument("--no-bundle", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    cfg = load_config()
    fraction = a.fraction if a.fraction is not None else (1.0 if a.full_scale else cfg["reduced_scale"]["sample_fraction"])
    mb = a.micro_batch or (8 if a.full_scale else cfg["reduced_scale"]["micro_batch_size"])
    if 32 % mb:
        ap.error("--micro-batch phải chia hết 32 (1, 2, 4, 8, 16, 32)")
    extra = (PAPER_TRAINING_EXTRA if a.full_scale else []) + ["--micro_batch_size", str(mb), "--grad_accum", str(32 // mb)]

    import ablation
    configs = a.configs or ablation.ORDER
    env = environment_report()
    log.info(f"environment: {env}")
    log.info(f"plan: seeds={a.seeds} fraction={fraction:g} full_scale={a.full_scale} configs={configs} extra={extra} mof={a.mof}")
    import torch
    if a.full_scale and not torch.cuda.is_available():
        log.warning("--full-scale trên CPU: ước tính ~39 giờ/cấu hình. Nên dùng máy có GPU NVIDIA.")

    ensure_data(cfg, a.dry_run)

    if not a.skip_ablation:
        step(f"ablation: {len(configs)} cấu hình × seeds {a.seeds}")
        if not a.dry_run:
            if not (PROCESSED / f"ablation_basic_f{fraction:g}.json").exists():
                import prepare_data
                prepare_data.build_ablation_sets(cfg, fraction)
            ablation.run(configs, fraction, a.seeds, extra)
            step("McNemar tests")
            import ablation_stats
            ablation_stats.run(f"{fraction:g}", ablation_seeds_present(fraction))

    if a.mof:
        models = [f"local:{ablation.run_dir(c, fraction, s) / 'last_model.pt'}"
                  for s in a.seeds for c in ("basic", "basic_aug", "basic_mof", "basic_aug_mof")]
        models = [m for m in models if Path(m[6:]).exists()]
        step(f"MOF token-wise recheck: {len(models)} checkpoint")
        if not a.dry_run and models:
            run_mof_merged(models)

    step("figures")
    if not a.dry_run:
        import visualization
        visualization.make_all()

    if not a.no_bundle and not a.dry_run:
        out = bundle()
        log.info(f"đóng gói kết quả: {out}")
    log.info("DONE")


if __name__ == "__main__":
    main()
