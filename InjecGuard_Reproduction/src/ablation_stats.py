"""Paired exact McNemar tests between ablation configurations -> results/ablation_mcnemar.csv."""
import pandas as pd
from scipy.stats import binomtest

from common import RESULTS

PAIRS = [("basic", "basic_mof"), ("basic_aug", "basic_aug_mof"), ("basic_aug_mof_ft", "basic_aug_mof"),
         ("basic", "basic_aug"), ("basic_mof", "basic_aug_mof")]


def run(fraction="0.1", seeds=(42,)):
    """Compute McNemar for one fraction and merge into the CSV, keeping rows of other fractions."""
    p = pd.read_csv(RESULTS / "ablation_predictions.csv", keep_default_na=False)
    p["ok"] = p.pred.astype(int) == p.label.astype(int)
    rows = []
    for seed in seeds:
        for ck in ("best", "last"):
            for a, b in PAIRS:
                for ds in ("NotInject", "WildGuard", "BIPIA"):
                    A = p[(p.model == f"{a}_f{fraction}_s{seed}-{ck}") & (p.dataset == ds)].set_index("sample_id").ok
                    B = p[(p.model == f"{b}_f{fraction}_s{seed}-{ck}") & (p.dataset == ds)].set_index("sample_id").ok
                    A, B = A.align(B, join="inner")
                    if A.empty:
                        continue
                    n01, n10 = int((A & ~B).sum()), int((~A & B).sum())
                    pv = binomtest(min(n01, n10), n01 + n10, 0.5).pvalue if n01 + n10 else 1.0
                    rows.append(dict(fraction=float(fraction), seed=seed, checkpoint=ck, A=a, B=b, dataset=ds, n=len(A), acc_A=100 * A.mean(),
                                     acc_B=100 * B.mean(), diff_pp=100 * (B.mean() - A.mean()), A_only=n01, B_only=n10,
                                     mcnemar_exact_p=pv))
    d = pd.DataFrame(rows)
    out = RESULTS / "ablation_mcnemar.csv"
    if out.exists():
        old = pd.read_csv(out)
        if "fraction" in old.columns:  # files written before this column existed cannot be attributed; drop them
            old = old[old.fraction.astype(float) != float(fraction)]
            d = pd.concat([old, d], ignore_index=True)
    d.to_csv(out, index=False)
    return d


if __name__ == "__main__":
    print(run().round(4).to_string())
