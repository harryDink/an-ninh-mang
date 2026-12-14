"""InjecGuard reproduction - entry point.

Modes
  smoke     : environment check + tiny evaluation (3 samples/subset) + 4-step training run
  download  : datasets (pinned commit) + model checkpoints (pinned revisions)
  prepare   : data audit + ablation training sets
  eval      : Experiment 1-2 (Table 1 / NotInject) on available checkpoints
  mof       : Experiment 3 token-wise recheck (official model + trained ablation models if present)
  ablation  : Experiment 4 reduced-scale Table-2 ablation (trains 5 models on CPU - hours)
  figures   : regenerate all figures from results/*.csv
  full      : download -> prepare -> eval -> ablation -> mof -> figures
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from common import CKPT, environment_report, get_logger, load_config  # noqa: E402

log = get_logger("main", "main.log")


def smoke():
    import evaluate, prepare_data, train
    log.info(f"environment: {environment_report()}")
    cfg = load_config()
    prepare_data.build_test_table(cfg)
    prepare_data.build_ablation_sets(cfg, 0.01)
    evaluate.run(["InjecGuard[HF,eval.py]", "Fmops"], limit=3, force=True, tag="__smoke")
    from common import PROCESSED
    train.train(train.build_parser().parse_args(
        ["--train_file", str(PROCESSED / "ablation_basic_f0.01.json"), "--out_dir", str(CKPT / "smoke"),
         "--max_steps", "4", "--eval_every", "4", "--log_every", "1"]))
    log.info("SMOKE TEST OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["smoke", "download", "prepare", "eval", "mof", "ablation", "figures", "full"])
    ap.add_argument("--fraction", type=float, default=None)
    ap.add_argument("--seeds", nargs="+", type=int, default=None)
    a = ap.parse_args()
    cfg = load_config()
    fraction = a.fraction or cfg["reduced_scale"]["sample_fraction"]
    seeds = a.seeds or cfg["reduced_scale"]["seeds"]

    if a.mode == "smoke":
        return smoke()
    if a.mode in ("download", "full"):
        import download_data
        download_data.download_datasets(cfg); download_data.download_models(cfg)
    if a.mode in ("prepare", "full"):
        import prepare_data
        t = prepare_data.build_test_table(cfg); prepare_data.audit(cfg, t); prepare_data.build_ablation_sets(cfg, fraction)
    if a.mode in ("eval", "full"):
        import evaluate
        evaluate.run(list(evaluate.VARIANTS))
    if a.mode in ("ablation", "full"):
        import ablation
        ablation.run(ablation.ORDER, fraction, seeds)
        import ablation_stats
        ablation_stats.run(f"{fraction:g}", seeds)
    if a.mode in ("mof", "full"):
        import mof
        models = ["InjecGuard"]
        for c in ("basic", "basic_aug", "basic_mof", "basic_aug_mof"):
            for s in seeds:
                p = CKPT / "ablation" / f"{c}_f{fraction:g}_s{s}" / "last_model.pt"
                if p.exists():
                    models.append(f"local:{p}")
        mof.run(models)
    if a.mode in ("figures", "full", "eval", "ablation"):
        import visualization
        visualization.make_all()


if __name__ == "__main__":
    main()
