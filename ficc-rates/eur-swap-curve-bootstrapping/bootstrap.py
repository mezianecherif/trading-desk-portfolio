"""
EUR swap curve bootstrapping under dual-curve discounting.

1. Bootstrap the €STR OIS discount curve from OIS par rates (annual fixed vs compounded €STR).
2. Bootstrap the EURIBOR 6M projection curve from IRS par rates (annual 30/360 fixed vs
   semi-annual EURIBOR 6M), discounting every cash flow on the OIS curve.
3. Interpolate zero rates with a cubic spline, extract 6M forwards, and run no-arbitrage checks:
   monotonic discount factors, positive and smooth forwards, inputs repriced to < 0.01 bp.

Market quotes are illustrative (shape of a late-2025 EUR curve), so the script runs offline.
Usage: python bootstrap.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.interpolate import CubicSpline
from scipy.optimize import brentq

OUT = Path(__file__).parent / "output"

# ---------------------------------------------------------------- illustrative market quotes (%)
OIS = {0.25: 1.93, 0.5: 1.91, 1: 1.90, 2: 1.98, 3: 2.07, 4: 2.15, 5: 2.22, 7: 2.35, 10: 2.50,
       12: 2.58, 15: 2.66, 20: 2.70, 25: 2.66, 30: 2.60}
EURIBOR_6M_FIXING = 2.08
IRS_6M = {1: 2.10, 2: 2.16, 3: 2.24, 4: 2.31, 5: 2.38, 7: 2.50, 10: 2.65, 12: 2.73, 15: 2.81,
          20: 2.84, 25: 2.79, 30: 2.72}


def interp_par(quotes: dict, years: np.ndarray) -> np.ndarray:
    """Linear interpolation of par rates on the annual grid (market-standard simplification)."""
    t, r = np.array(list(quotes)), np.array(list(quotes.values())) / 100
    return np.interp(years, t, r)


# ---------------------------------------------------------------- 1) OIS discount curve
def bootstrap_ois() -> dict[float, float]:
    df: dict[float, float] = {0.0: 1.0}
    for t, r in OIS.items():                       # money-market part: single payment
        if t <= 1:
            df[t] = 1 / (1 + r / 100 * t)
    years = np.arange(2, 31)
    par = interp_par(OIS, years)
    annuity = df[1.0]
    for n, r in zip(years, par):                   # annual fixed leg: r * sum(DF) = 1 - DF_n
        df[float(n)] = (1 - r * annuity) / (1 + r)
        annuity += df[float(n)]
    return dict(sorted(df.items()))


def log_linear(df: dict[float, float], t: float) -> float:
    ts = np.array(list(df))
    lds = np.log(np.array(list(df.values())))
    return float(np.exp(np.interp(t, ts, lds)))


# ---------------------------------------------------------------- 2) EURIBOR 6M projection curve
def bootstrap_projection(ois: dict[float, float]) -> dict[float, float]:
    """Pseudo discount factors P6(t) such that F(t-0.5, t) = (P6(t-0.5)/P6(t) - 1) / 0.5."""
    p6: dict[float, float] = {0.0: 1.0, 0.5: 1 / (1 + EURIBOR_6M_FIXING / 100 * 0.5)}
    years = np.arange(1, 31)
    par = interp_par(IRS_6M, years)
    for n, k in zip(years, par):
        fixed_pv = k * sum(log_linear(ois, float(i)) for i in range(1, n + 1))

        def float_pv(p_n: float) -> float:
            # unknown point P6(n); P6(n - 0.5) log-linear between P6(n - 1) and P6(n)
            trial = {**p6, float(n): p_n}
            trial[n - 0.5] = np.sqrt(trial[float(n - 1)] * p_n) if n - 0.5 not in p6 else p6[n - 0.5]
            pv = 0.0
            for j in np.arange(0.5, n + 0.01, 0.5):
                fwd = (trial[j - 0.5] / trial[j] - 1) / 0.5
                pv += 0.5 * fwd * log_linear(ois, j)
            return pv - fixed_pv

        p_n = brentq(float_pv, 0.2, 1.2)
        p6[float(n)] = p_n
        if n - 0.5 not in p6:
            p6[n - 0.5] = np.sqrt(p6[float(n - 1)] * p_n)
    return dict(sorted(p6.items()))


def reprice_errors(ois: dict, p6: dict) -> pd.DataFrame:
    rows = []
    for n, k in IRS_6M.items():
        annuity = sum(log_linear(ois, float(i)) for i in range(1, n + 1))
        flt = sum(0.5 * (log_linear(p6, j - 0.5) / log_linear(p6, j) - 1) / 0.5 * log_linear(ois, j)
                  for j in np.arange(0.5, n + 0.01, 0.5))
        rows.append({"tenor": f"{n}Y", "market_%": k, "model_%": flt / annuity * 100,
                     "error_bp": (flt / annuity * 100 - k) * 100})
    return pd.DataFrame(rows)


def main() -> None:
    import matplotlib.pyplot as plt   # imported here so the curve functions work without matplotlib

    OUT.mkdir(exist_ok=True)
    ois = bootstrap_ois()
    p6 = bootstrap_projection(ois)

    # zero rates (continuous) and cubic spline
    t_ois = np.array([t for t in ois if t > 0])
    z_ois = -np.log([ois[t] for t in t_ois]) / t_ois
    t_p6 = np.array([t for t in p6 if t > 0])
    z_p6 = -np.log([p6[t] for t in t_p6]) / t_p6
    spl_ois, spl_p6 = CubicSpline(t_ois, z_ois), CubicSpline(t_p6, z_p6)

    grid = np.linspace(0.5, 30, 300)
    df_grid = np.exp(-spl_ois(grid) * grid)
    p6_grid = np.exp(-spl_p6(grid) * grid)
    fwd6 = (np.exp(-spl_p6(grid - 0.5) * (grid - 0.5)) / p6_grid - 1) / 0.5

    # ---------------------------------------------------------------- no-arbitrage checks
    errors = reprice_errors(ois, p6)
    checks = {
        "OIS discount factors strictly decreasing": bool(np.all(np.diff(df_grid) < 0)),
        "6M forwards positive": bool(np.all(fwd6 > 0)),
        "max |forward jump| between grid points (bp)": float(np.max(np.abs(np.diff(fwd6))) * 1e4),
        "max IRS repricing error (bp)": float(errors["error_bp"].abs().max()),
    }
    print("EUR dual-curve bootstrap")
    print(errors.round(4).to_string(index=False))
    for k, v in checks.items():
        print(f"  {k}: {v if isinstance(v, bool) else round(v, 4)}")

    table = pd.DataFrame({"t": [1, 2, 5, 10, 20, 30]})
    table["OIS zero %"] = spl_ois(table["t"]) * 100
    table["6M proj zero %"] = spl_p6(table["t"]) * 100
    table["basis bp"] = (table["6M proj zero %"] - table["OIS zero %"]) * 100
    print(table.round(3).to_string(index=False))
    table.round(4).to_csv(OUT / "curves.csv", index=False)

    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
    ax[0].plot(grid, spl_ois(grid) * 100, label="€STR OIS zero")
    ax[0].plot(grid, spl_p6(grid) * 100, label="EURIBOR 6M projection zero")
    ax[0].scatter(list(OIS), list(OIS.values()), s=12, c="grey", label="OIS par quotes")
    ax[0].set(title="Zero curves (cubic spline)", xlabel="Maturity (y)", ylabel="%")
    ax[0].legend()
    ax[1].plot(grid, fwd6 * 100, color="tab:red")
    ax[1].set(title="EURIBOR 6M forward curve", xlabel="Fixing date (y)", ylabel="%")
    fig.tight_layout()
    fig.savefig(OUT / "curves.png", dpi=130)
    print(f"Chart: {OUT / 'curves.png'}")


if __name__ == "__main__":
    main()
