"""Non-parametric tests used in the analysis, implemented with NumPy only.

wilcoxon(x, y): two-sided Wilcoxon signed-rank test on paired samples; zero differences are dropped
  (Wilcoxon's method), tied ranks are averaged, and the p-value uses the normal approximation with tie
  correction, which is accurate for the large samples used here (hundreds of paired operations).
spearman(a, b): Spearman's rank correlation with average ranks for ties; two-sided p-value from an
  exact permutation test when n <= 8, otherwise from 100,000 random permutations.
"""
import math

import numpy as np


def rankdata(a):
    a = np.asarray(a, dtype=float)
    order = np.argsort(a, kind="mergesort")
    ranks = np.empty(len(a))
    sa = a[order]
    i = 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and sa[j + 1] == sa[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return ranks


def wilcoxon(x, y):
    d = np.asarray(x, float) - np.asarray(y, float)
    d = d[d != 0]
    n = len(d)
    if n == 0:
        return dict(n=0, W=0.0, z=0.0, p=1.0)
    r = rankdata(np.abs(d))
    w_plus = float(r[d > 0].sum())
    mean = n * (n + 1) / 4.0
    _, counts = np.unique(np.abs(d), return_counts=True)
    var = n * (n + 1) * (2 * n + 1) / 24.0 - float((counts ** 3 - counts).sum()) / 48.0
    z = (w_plus - mean) / math.sqrt(var) if var > 0 else 0.0
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return dict(n=n, W=w_plus, z=z, p=p)


def spearman(a, b, n_perm=100_000, seed=2102):
    ra, rb = rankdata(a), rankdata(b)
    rho = float(np.corrcoef(ra, rb)[0, 1])
    n = len(ra)
    rng = np.random.default_rng(seed)
    if n <= 8:
        import itertools
        perms = [np.array(p) for p in itertools.permutations(range(n))]
        null = np.array([np.corrcoef(ra, rb[p])[0, 1] for p in perms])
    else:
        null = np.array([np.corrcoef(ra, rng.permutation(rb))[0, 1] for _ in range(n_perm)])
    p = float((np.abs(null) >= abs(rho) - 1e-12).mean())
    return dict(n=n, rho=rho, p=max(p, 1.0 / (len(null) + 1)))


def iqr(v):
    q1, q3 = np.percentile(v, [25, 75])
    return float(q3 - q1)


if __name__ == "__main__":  # self-check against textbook examples
    x = [125, 115, 130, 140, 140, 115, 140, 125, 140, 135]
    y = [110, 122, 125, 120, 140, 124, 123, 137, 135, 145]
    print("wilcoxon", wilcoxon(x, y))   # W+ = 27, n = 9 after dropping the zero
    print("spearman", spearman([1, 2, 3, 4, 5], [2, 1, 4, 3, 5]))  # rho = 0.8
