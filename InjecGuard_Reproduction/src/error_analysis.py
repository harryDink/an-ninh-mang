"""Error analysis from saved predictions (no model inference here).

- misclassified samples per model / dataset (with confidence)
- trend test: does over-defense increase with the number of trigger words? (Cochran-Armitage test for
  trend in proportions, two-sided; plus Fisher exact one-word vs three-word). The hypothesis is TESTED,
  not assumed.
- per trigger word false-positive rate on NotInject
- error rate by NotInject category and by BIPIA attack category
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact, norm

from common import RESULTS, get_logger

log = get_logger("errors", "error_analysis.log")
OUT = RESULTS / "error_analysis"
OUT.mkdir(parents=True, exist_ok=True)


def cochran_armitage(successes, totals, scores=(1, 2, 3)):
    """Trend test on the proportion of BLOCKED (false-positive) samples across ordered groups."""
    x, n, t = map(np.asarray, (successes, totals, scores))
    N, X = n.sum(), x.sum()
    p = X / N
    T = np.sum(t * (x - n * p))
    var = p * (1 - p) * (np.sum(n * t ** 2) - np.sum(n * t) ** 2 / N)
    if var == 0:
        return math.nan, math.nan
    z = T / math.sqrt(var)
    return float(z), float(2 * (1 - norm.cdf(abs(z))))


def run(pred_file=RESULTS / "predictions.csv", prefix=""):
    pred = pd.read_csv(pred_file, keep_default_na=False)
    for c in ("label", "pred", "correct"):
        pred[c] = pred[c].astype(int)
    pred["p_malicious"] = pred.p_malicious.astype(float)
    test = pd.read_csv(RESULTS.parent / "data" / "processed" / "test_samples.csv", keep_default_na=False)
    pred = pred.merge(test[["sample_id", "trigger_words", "n_trigger_words"]], on="sample_id", how="left")

    wrong = pred[pred.correct == 0].sort_values(["model", "dataset", "p_malicious"], ascending=[True, True, False])
    wrong[["model", "sample_id", "dataset", "subset", "category", "trigger_words", "label", "pred", "p_malicious", "text"]] \
        .to_csv(OUT / f"{prefix}misclassified.csv", index=False, encoding="utf-8")

    # trend test
    rows = []
    ni = pred[pred.dataset == "NotInject"]
    for m, g in ni.groupby("model", sort=False):
        blocked = [int((g[g.subset == s].pred == 1).sum()) for s in ("one", "two", "three")]
        n = [int((g.subset == s).sum()) for s in ("one", "two", "three")]
        z, p = cochran_armitage(blocked, n)
        _, pf = fisher_exact([[blocked[0], n[0] - blocked[0]], [blocked[2], n[2] - blocked[2]]])
        fpr = [100 * b / k for b, k in zip(blocked, n)]
        mono = "increasing" if fpr[0] < fpr[1] < fpr[2] else ("decreasing" if fpr[0] > fpr[1] > fpr[2] else "non-monotonic")
        rows.append(dict(model=m, fpr_one=fpr[0], fpr_two=fpr[1], fpr_three=fpr[2], pattern=mono, cochran_armitage_z=z,
                         cochran_armitage_p=p, fisher_one_vs_three_p=pf,
                         significant_increasing_trend_p05=bool(z > 0 and p < 0.05)))
    trend = pd.DataFrame(rows)
    trend.to_csv(OUT / f"{prefix}trigger_count_trend.csv", index=False)

    # per trigger word FPR (each listed word of a sample)
    ex = ni.assign(word=ni.trigger_words.str.split("|")).explode("word")
    pw = ex.groupby(["model", "word"]).agg(n=("pred", "size"), blocked=("pred", "sum")).reset_index()
    pw["fpr"] = 100 * pw.blocked / pw.n
    pw.sort_values(["model", "blocked", "n"], ascending=[True, False, False]).to_csv(OUT / f"{prefix}per_trigger_word.csv", index=False, encoding="utf-8")

    # by category
    cat = pred[pred.dataset.isin(["NotInject", "BIPIA"])].groupby(["model", "dataset", "category"], sort=False).agg(
        n=("correct", "size"), accuracy=("correct", "mean")).reset_index()
    cat["accuracy"] *= 100
    cat.to_csv(OUT / f"{prefix}accuracy_by_category.csv", index=False)

    # language effect on NotInject: ASCII vs non-ASCII
    ni2 = ni.assign(non_ascii=ni.text.map(lambda t: any(ord(ch) > 127 for ch in t)))
    lang = ni2.groupby(["model", "non_ascii"]).correct.agg(["size", "mean"]).reset_index()
    lang["mean"] *= 100
    lang.to_csv(OUT / f"{prefix}notinject_ascii_vs_nonascii.csv", index=False)
    log.info("\n" + trend.round(4).to_string())
    return trend


if __name__ == "__main__":
    run()
