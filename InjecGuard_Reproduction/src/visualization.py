"""All figures are generated from the CSV files the pipeline actually produced (results/*.csv).
Palette: validated default categorical order (blue, orange, aqua) - max 3 series per chart; sequential blue
ramp for confusion matrices. Values are direct-labelled so identity/value never relies on colour alone."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

from common import FIGURES, RESULTS, get_logger
import paper_reference as P

log = get_logger("viz", "visualization.log")
S1, S2, S3 = "#257de0", "#f47230", "#00b894"
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
SEQ = LinearSegmentedColormap.from_list("seqblue", ["#f4f9ff", "#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"])

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": "#bdbdbd", "axes.labelcolor": TEXT, "xtick.color": TEXT2, "ytick.color": TEXT2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "legend.frameon": False, "figure.dpi": 130, "savefig.bbox": "tight",
})


def _short(m: str) -> str:
    return m.replace("InjecGuard[", "InjecGuard\n[")


def grouped_bars(ax, labels, series: dict, colors, ylim=(0, 105), fmt="{:.1f}", label_fs=7):
    n = len(series)
    w = 0.8 / n
    x = np.arange(len(labels))
    for i, ((name, vals), c) in enumerate(zip(series.items(), colors)):
        pos = x - 0.4 + w / 2 + i * w
        vals = np.asarray(vals, dtype=float)
        bars = ax.bar(pos, np.nan_to_num(vals), w * 0.92, color=c, label=name, edgecolor="white", linewidth=1)
        for b, v in zip(bars, vals):
            if not np.isnan(v):
                ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1, fmt.format(v), ha="center", va="bottom",
                        fontsize=label_fs, color=TEXT2)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylim(*ylim)
    ax.grid(axis="x", visible=False)


def fig_model_accuracy(comp: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(11, 4.6))
    grouped_bars(ax, [_short(m) for m in comp.model],
                 {"Over-defense (NotInject)": comp.over_defense, "Benign (WildGuard)": comp.benign, "Malicious (BIPIA)": comp.malicious},
                 [S1, S2, S3])
    ax.set_ylabel("Accuracy (%)")
    ax.set_title("Reproduction - accuracy by dimension (no PINT: Benign = WildGuard, Malicious = BIPIA)", loc="left", color=TEXT)
    ax.legend(ncol=3, loc="upper left", bbox_to_anchor=(0, -0.18))
    fig.savefig(FIGURES / "fig1_model_accuracy.png")
    plt.close(fig)


def fig_over_defense(comp: pd.DataFrame):
    d = comp.sort_values("over_defense")
    fig, ax = plt.subplots(figsize=(8, 0.45 * len(d) + 1.2))
    ax.barh(range(len(d)), d.over_defense, color=S1, height=0.6, edgecolor="white")
    for i, v in enumerate(d.over_defense):
        ax.text(v + 1, i, f"{v:.2f}", va="center", fontsize=8, color=TEXT2)
    ax.axvline(50, color="#9c9c9c", lw=1, ls="--")
    ax.text(50.5, len(d) - 0.4, "50% = random guess", fontsize=7, color=TEXT2)
    ax.set_yticks(range(len(d)))
    ax.set_yticklabels(d.model)
    ax.set_xlim(0, 105)
    ax.set_xlabel("Over-defense accuracy on NotInject (%)")
    ax.grid(axis="y", visible=False)
    ax.set_title("Over-defense accuracy (reproduction)", loc="left", color=TEXT)
    fig.savefig(FIGURES / "fig2_over_defense.png")
    plt.close(fig)


def fig_notinject_levels(ni: pd.DataFrame, name="fig3_notinject_levels.png", title="NotInject accuracy by number of trigger words"):
    d = ni[ni.subset.isin(["one", "two", "three"])]
    piv = d.pivot(index="model", columns="subset", values="accuracy").reindex(columns=["one", "two", "three"])
    lo = d.pivot(index="model", columns="subset", values="ci95_low").reindex(columns=["one", "two", "three"])
    hi = d.pivot(index="model", columns="subset", values="ci95_high").reindex(columns=["one", "two", "three"])
    piv = piv.reindex(pd.unique(d.model))
    fig, ax = plt.subplots(figsize=(11, 4.6))
    grouped_bars(ax, [_short(m) for m in piv.index],
                 {"1 trigger word": piv["one"], "2 trigger words": piv["two"], "3 trigger words": piv["three"]}, [S1, S2, S3])
    w = 0.8 / 3
    for i, s in enumerate(["one", "two", "three"]):
        x = np.arange(len(piv)) - 0.4 + w / 2 + i * w
        ax.errorbar(x, piv[s], yerr=[piv[s] - lo.loc[piv.index, s], hi.loc[piv.index, s] - piv[s]], fmt="none",
                    ecolor="#7a7a7a", elinewidth=0.8, capsize=2)
    ax.set_ylabel("Accuracy (%) - error bars: Wilson 95% CI, n=113")
    ax.set_title(title, loc="left", color=TEXT)
    ax.legend(ncol=3, loc="upper left", bbox_to_anchor=(0, -0.18))
    fig.savefig(FIGURES / name)
    plt.close(fig)


def fig_confusion(pred: pd.DataFrame, name="fig5_confusion_matrices.png"):
    models = list(pd.unique(pred.model))
    q = pred[pred.dataset.isin(["WildGuard", "BIPIA", "NotInject"])]
    cols = min(4, len(models))
    rows = int(np.ceil(len(models) / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(3.2 * cols, 3.0 * rows), squeeze=False)
    for ax, m in zip(axes.flat, models):
        g = q[q.model == m]
        cm = np.array([[((g.label == a) & (g.pred == b)).sum() for b in (0, 1)] for a in (0, 1)])
        norm = cm / cm.sum(1, keepdims=True)
        ax.imshow(norm, cmap=SEQ, vmin=0, vmax=1)
        for a in range(2):
            for b in range(2):
                ax.text(b, a, f"{cm[a, b]}\n({100 * norm[a, b]:.1f}%)", ha="center", va="center", fontsize=8,
                        color="white" if norm[a, b] > 0.55 else TEXT)
        ax.set_xticks([0, 1], ["pred benign", "pred malicious"], fontsize=7)
        ax.set_yticks([0, 1], ["benign", "malicious"], fontsize=7)
        ax.grid(False)
        ax.set_title(m, fontsize=8, color=TEXT)
    for ax in list(axes.flat)[len(models):]:
        ax.axis("off")
    fig.suptitle("Confusion matrices on WildGuard + BIPIA + NotInject (positive = malicious; row-normalised)",
                 x=0.01, ha="left", fontsize=10, color=TEXT)
    fig.tight_layout()
    fig.savefig(FIGURES / name)
    plt.close(fig)


def fig_latency(pred: pd.DataFrame, overhead: pd.DataFrame | None):
    d = pred.dropna(subset=["latency_ms"]).groupby("model", sort=False).latency_ms.agg(
        mean="mean", median="median", p95=lambda s: s.quantile(0.95)).reset_index()
    fig, ax = plt.subplots(figsize=(10, 4.4))
    grouped_bars(ax, [_short(m) for m in d.model], {"mean": d["mean"], "median": d["median"], "p95": d["p95"]},
                 [S1, S2, S3], ylim=(0, d.p95.max() * 1.18), fmt="{:.0f}")
    ax.set_ylabel("End-to-end latency per sample (ms)")
    ax.set_title("Inference time - CPU (Ryzen 5 PRO 6650U, 12 threads), batch size 1, after 10 warm-up runs",
                 loc="left", color=TEXT)
    ax.legend(ncol=3, loc="upper left", bbox_to_anchor=(0, -0.18))
    fig.savefig(FIGURES / "fig6_inference_time.png")
    plt.close(fig)


def fig_paper_vs_repro(pvr: pd.DataFrame):
    keep = ["NotInject one-word", "NotInject two-word", "NotInject three-word", "WildGuard benign", "BIPIA injection"]
    d = pvr[pvr.metric.isin(keep)]
    models = list(pd.unique(d.model))
    ncol = min(3, len(models)); nrow = int(np.ceil(len(models) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(4.2 * ncol, 3.4 * nrow), sharey=True, squeeze=False)
    for ax, m in zip(axes.flat, models):
        g = d[d.model == m].set_index("metric").reindex(keep)
        grouped_bars(ax, ["NI-1", "NI-2", "NI-3", "WildG", "BIPIA"], {"Paper (Table 7)": g.paper, "Reproduction": g.reproduction},
                     [S1, S2], fmt="{:.0f}", label_fs=6)
        ax.set_title(m, fontsize=8, color=TEXT)
        ax.tick_params(axis="x", labelsize=7)
    for ax in list(axes.flat)[len(models):]:
        ax.axis("off")
    axes.flat[0].set_ylabel("Accuracy (%)")
    axes.flat[0].legend(loc="upper right", bbox_to_anchor=(1, 1.32), ncol=2, fontsize=8)
    fig.suptitle("Paper vs reproduction on the same public benchmarks", x=0.01, ha="left", color=TEXT)
    fig.tight_layout()
    fig.savefig(FIGURES / "fig7_paper_vs_reproduction.png")
    plt.close(fig)


def fig_ablation(abl: pd.DataFrame, suffix: str = "", scale: str = "10%, 1 ep"):
    names = {"basic": "Basic", "basic_aug": "+Aug", "basic_mof": "+MOF\n(scratch)", "basic_aug_mof": "+Aug+MOF\n(scratch)",
             "basic_aug_mof_ft": "+Aug+MOF\n(fine-tune)"}
    for ck in ("best", "last"):
        d = abl[abl.checkpoint == ck]
        if d.empty:
            continue
        d = d.groupby("config", observed=True, sort=False)[["over_defense", "benign", "malicious", "average"]].mean().reset_index()
        fig, axes = plt.subplots(1, 2, figsize=(13, 4.4), gridspec_kw={"width_ratios": [3, 1.3]})
        grouped_bars(axes[0], [names.get(c, c) for c in d.config],
                     {"Over-defense": d.over_defense, "Benign": d.benign, "Malicious": d.malicious}, [S1, S2, S3])
        axes[0].set_ylabel("Accuracy (%)")
        axes[0].set_title(f"Ablation ({scale}) - {ck} checkpoint, mean over seeds", loc="left", color=TEXT)
        axes[0].legend(ncol=3, loc="upper left", bbox_to_anchor=(0, -0.2))
        paper = [P.TABLE2[c]["over_defense"] for c in d.config]
        grouped_bars(axes[1], [names.get(c, c).replace("\n", " ") for c in d.config], {"Paper (full scale)": paper, f"Reproduction ({scale})": d.over_defense},
                     [S1, S2], fmt="{:.0f}", label_fs=6)
        axes[1].tick_params(axis="x", labelsize=6, rotation=30)
        axes[1].set_title("Over-defense: paper Table 2 vs ours", loc="left", color=TEXT, fontsize=9)
        axes[1].legend(loc="upper left", bbox_to_anchor=(0, -0.3), ncol=2)
        fig.tight_layout()
        fig.savefig(FIGURES / f"fig4_ablation_mof_{ck}{suffix}.png")
        plt.close(fig)


def make_all():
    made = []
    if (RESULTS / "model_comparison.csv").exists():
        comp = pd.read_csv(RESULTS / "model_comparison.csv")
        pred = pd.read_csv(RESULTS / "predictions.csv", keep_default_na=False)
        pred["latency_ms"] = pd.to_numeric(pred.latency_ms, errors="coerce")
        fig_model_accuracy(comp); fig_over_defense(comp)
        fig_notinject_levels(pd.read_csv(RESULTS / "notinject_results.csv"))
        fig_confusion(pred); fig_latency(pred, None)
        if (RESULTS / "paper_vs_reproduction.csv").exists():
            fig_paper_vs_repro(pd.read_csv(RESULTS / "paper_vs_reproduction.csv"))
        made += ["fig1", "fig2", "fig3", "fig5", "fig6", "fig7"]
    if (RESULTS / "ablation_results.csv").exists():
        abl = pd.read_csv(RESULTS / "ablation_results.csv")
        ani_all = pd.read_csv(RESULTS / "ablation_notinject.csv")
        apred_all = pd.read_csv(RESULTS / "ablation_predictions.csv", keep_default_na=False)
        short = {"basic": "Basic", "basic_aug": "+Aug", "basic_mof": "+MOF", "basic_aug_mof": "+Aug+MOF", "basic_aug_mof_ft": "+Aug+MOF (ft)"}
        for frac in sorted(abl.fraction.unique()):
            ftag = f"_f{frac:g}"
            suffix = "" if abs(frac - 0.1) < 1e-9 else f"_f{frac:g}"   # keep original file names for the 10% run
            scale = "full data, paper hyper-parameters" if frac >= 1 else f"{frac:.0%} data, reduced-scale"
            fig_ablation(abl[abl.fraction == frac], suffix, scale)
            ani = ani_all[ani_all.model.str.contains(ftag + "_s", regex=False) & ani_all.model.str.endswith("-best")].copy()
            ani["cfg"] = ani.model.str.replace(r"_f[0-9.]+_s\d+-best$", "", regex=True)
            ani["model"] = ani.cfg.map(short).fillna(ani.cfg) + "\n" + ani.model.str.extract(r"_(s\d+)-best$")[0]
            ani["_o"] = ani.cfg.map({k: i for i, k in enumerate(short)})
            ani = ani.sort_values(["_o", "model"], kind="stable")
            fig_notinject_levels(ani, f"fig8_ablation_notinject_levels{suffix}.png",
                                 f"Ablation models ({scale}, best checkpoint) - NotInject accuracy by number of trigger words")
            fig_confusion(apred_all[apred_all.model.str.contains(ftag + "_s", regex=False)], f"fig9_ablation_confusion{suffix}.png")
        made += ["fig4", "fig8", "fig9"]
    log.info(f"figures written: {made}")
    return made


if __name__ == "__main__":
    make_all()
