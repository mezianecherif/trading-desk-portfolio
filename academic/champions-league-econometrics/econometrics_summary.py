"""
What explains wins in the UEFA Champions League? Python reproduction of a GRETL project.

Dataset: 36 clubs (league phase), 5 variables
  Y  wins (0-8)            X1 goals scored          X2 shots on target
  X3 possession (%)        X4 squad market value (EUR m)
Rows are sorted by X4 (as saved from GRETL after the Goldfeld-Quandt sort).

Part 1  correlations, Y ~ X2 + X4, t-tests (significance, a2 = a4, one-sided),
        Chow test at a EUR 500m split, Fisher test for adding X1 and X3.
Part 2  all 15 subsets of {X1..X4} ranked by adj. R2 / AIC / BIC, chosen model Y ~ X1 + X4,
        Durbin-Watson, Breusch-Godfrey(1), Goldfeld-Quandt, White,
        quasi-difference (Cochrane-Orcutt style) correction and WLS weighted by 1/X4.

Usage: python econometrics_summary.py
"""
from __future__ import annotations

import warnings
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.stats.diagnostic import acorr_breusch_godfrey, het_white
from statsmodels.stats.stattools import durbin_watson

HERE = Path(__file__).parent
df = pd.read_csv(HERE / "data" / "champions_league.csv")
df.columns = ["Y", "X1", "X2", "X3", "X4"]
n = len(df)


def ols(y: str, xs: list[str], data: pd.DataFrame = df):
    return sm.OLS(data[y], sm.add_constant(data[xs])).fit()


def title(s: str) -> None:
    print(f"\n{'=' * 70}\n{s}\n{'=' * 70}")


# ------------------------------------------------------------------ PART 1
title("Part 1 - correlations with Y (t-stat for H0: rho = 0)")
for x in ["X1", "X2", "X3", "X4"]:
    r = df["Y"].corr(df[x])
    t = r * np.sqrt(n - 2) / np.sqrt(1 - r**2)
    print(f"  {x}: rho = {r:.4f}   t = {t:.2f}   (t crit 5% = {stats.t.ppf(0.975, n - 2):.2f})")

title("Part 1 - Y ~ X2 + X4")
m1 = ols("Y", ["X2", "X4"])
print(m1.summary().tables[1])
print(f"  R2 = {m1.rsquared:.3f}   F = {m1.fvalue:.2f}  (p = {m1.f_pvalue:.2e})")

# H0: a2 = a4
t_eq = m1.t_test("X2 - X4 = 0")
print(f"  H0 a2 = a4: t = {float(np.squeeze(t_eq.tvalue)):.2f}, p = {float(t_eq.pvalue):.4f}")
# One-sided H0: a2 <= 0 vs H1: a2 > 0
t2 = m1.tvalues["X2"]
print(f"  H0 a2 <= 0 (one-sided): t = {t2:.3f} vs t crit {stats.t.ppf(0.95, m1.df_resid):.3f}")

# Chow test: squad value below / above EUR 500m
low, high = df[df["X4"] < 500], df[df["X4"] >= 500]
rss_p = m1.ssr
rss_u = ols("Y", ["X2", "X4"], low).ssr + ols("Y", ["X2", "X4"], high).ssr
k = 3
F_chow = ((rss_p - rss_u) / k) / (rss_u / (n - 2 * k))
print(f"\n  Chow test (X4 < / >= 500, n = {len(low)}/{len(high)}): F = {F_chow:.2f} "
      f"vs F crit 5% ({k},{n - 2 * k}) = {stats.f.ppf(0.95, k, n - 2 * k):.2f} -> "
      f"{'break' if F_chow > stats.f.ppf(0.95, k, n - 2 * k) else 'no structural break'}")

# Fisher test: add X1 and X3
m_full = ols("Y", ["X1", "X2", "X3", "X4"])
F_add = ((m1.ssr - m_full.ssr) / 2) / (m_full.ssr / m_full.df_resid)
print(f"  Fisher test, add X1 & X3: F = {F_add:.2f} vs F crit (2,{int(m_full.df_resid)}) = "
      f"{stats.f.ppf(0.95, 2, m_full.df_resid):.2f} -> {'reject H0, keep them' if F_add > stats.f.ppf(0.95, 2, m_full.df_resid) else 'do not reject'}")

# ------------------------------------------------------------------ PART 2
title("Part 2 - all 15 models")
rows = []
for r in range(1, 5):
    for xs in combinations(["X1", "X2", "X3", "X4"], r):
        m = ols("Y", list(xs))
        rows.append({"model": " + ".join(xs), "adj R2": m.rsquared_adj, "AIC": m.aic, "BIC": m.bic,
                     "all coefs signif. 10%": bool((m.pvalues.drop("const") < 0.10).all())})
table = pd.DataFrame(rows).sort_values("AIC")
print(table.round(3).to_string(index=False))

title("Part 2 - chosen model Y ~ X1 + X4")
m = ols("Y", ["X1", "X4"])
print(m.summary().tables[1])
print(f"  R2 = {m.rsquared:.3f}   AIC = {m.aic:.2f}   BIC = {m.bic:.2f}")

dw = durbin_watson(m.resid)
print(f"\n  Durbin-Watson = {dw:.2f}  (dL = 1.34, dU = 1.58 for n=36, k=2 -> "
      f"{'indecision zone' if 1.34 <= dw <= 1.58 else 'see table'})")
with warnings.catch_warnings():
    warnings.simplefilter("ignore", FutureWarning)
    lm, lm_p = acorr_breusch_godfrey(m, nlags=1)[:2]
print(f"  Breusch-Godfrey(1): LM = {lm:.2f}, p = {lm_p:.3f} -> "
      f"{'AR(1) at 10%' if lm_p < 0.10 else 'no AR(1)'}")
rho = sm.OLS(m.resid.values[1:], m.resid.values[:-1]).fit().params[0]
print(f"  rho_hat (e_t on e_t-1) = {rho:.3f}")

# Goldfeld-Quandt: sort by X4, drop 10 central obs, compare the two RSS
s = df.sort_values("X4")
first, last = s.iloc[:13], s.iloc[-13:]
rss1, rss2 = ols("Y", ["X1", "X4"], first).ssr, ols("Y", ["X1", "X4"], last).ssr
F_gq = max(rss1, rss2) / min(rss1, rss2)
print(f"\n  Goldfeld-Quandt (13 | 10 dropped | 13): RSS {max(rss1, rss2):.2f} / {min(rss1, rss2):.2f} = {F_gq:.2f} "
      f"vs F crit (10,10) = {stats.f.ppf(0.95, 10, 10):.2f}")
lm_w, p_w, f_w, fp_w = het_white(m.resid, m.model.exog)
print(f"  White test: F = {f_w:.2f}, p = {fp_w:.3f} -> {'heteroskedastic' if fp_w < 0.05 else 'homoskedastic'}")

title("Part 2 - corrections")
for r_used, label in ((0.16, "rho = 0.16 (value used in the report)"), (rho, f"rho = {rho:.3f} (estimated)")):
    d = pd.DataFrame({"DY": df["Y"] - r_used * df["Y"].shift(),
                      "DX1": df["X1"] - r_used * df["X1"].shift(),
                      "DX4": df["X4"] - r_used * df["X4"].shift()}).dropna()
    q = ols("DY", ["DX1", "DX4"], d)
    print(f"  Quasi-differences, {label}: DY = {q.params['const']:.2f} + {q.params['DX1']:.3f} DX1 "
          f"+ {q.params['DX4']:.5f} DX4   R2 = {q.rsquared:.3f}   level constant = {q.params['const'] / (1 - r_used):.2f}")

w = sm.WLS(df["Y"], sm.add_constant(df[["X1", "X4"]]), weights=1 / df["X4"] ** 2).fit()
print(f"  WLS (errors prop. to X4, i.e. divide by X4): Y = {w.params['const']:.2f} + {w.params['X1']:.3f} X1 "
      f"+ {w.params['X4']:.5f} X4")
robust = m.get_robustcov_results(cov_type="HC1")
print(f"  OLS with HC1 robust s.e.: t(X1) = {robust.tvalues[1]:.2f}, t(X4) = {robust.tvalues[2]:.2f}")
