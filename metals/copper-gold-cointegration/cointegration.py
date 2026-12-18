"""
Copper / gold cointegration statistical arbitrage.

1. Engle-Granger: OLS of log(copper) on log(gold) on a formation window gives the hedge ratio;
   ADF test on the residual spread checks cointegration.
2. Mean-reversion speed: AR(1) on the spread, half-life = -ln(2) / ln(phi).
3. Trading: z-score of the spread on the test window (formation mean / std, no look-ahead),
   enter at |z| > 1.75, exit at |z| < 0.25, stop at |z| > 4; dollar-neutral legs; costs 5 bp per leg.

Prices are simulated with a common stochastic trend. Usage: python cointegration.py
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import warnings

import statsmodels.api as sm
from statsmodels.tsa.stattools import adfuller

OUT = Path(__file__).parent / "output"
RNG = np.random.default_rng(11)


def simulate(n=1250) -> pd.DataFrame:
    dates = pd.bdate_range("2020-01-02", periods=n)
    trend = np.cumsum(RNG.normal(0.0002, 0.011, n))                 # shared macro / USD factor
    log_gold = np.log(1800) + trend + np.cumsum(RNG.normal(0, 0.003, n))
    spread = np.zeros(n)
    for t in range(1, n):                                           # stationary AR(1), phi = 0.94
        spread[t] = 0.94 * spread[t - 1] + RNG.normal(0, 0.012)
    log_cu = np.log(9000) + 1.35 * (log_gold - np.log(1800)) + spread
    return pd.DataFrame({"copper": np.exp(log_cu), "gold": np.exp(log_gold)}, index=dates)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    px = simulate()
    lp = np.log(px)
    split = int(len(px) * 0.5)
    form, test = lp.iloc[:split], lp.iloc[split:]

    ols = sm.OLS(form["copper"], sm.add_constant(form["gold"])).fit()
    alpha, beta = ols.params
    spread_f = form["copper"] - alpha - beta * form["gold"]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        adf_stat, adf_p = adfuller(spread_f, regression="c")[:2]
    ar = sm.OLS(spread_f.values[1:], sm.add_constant(spread_f.values[:-1])).fit()
    phi = ar.params[1]
    half_life = -np.log(2) / np.log(phi)
    print(f"Hedge ratio beta = {beta:.3f} (t = {ols.tvalues.iloc[1]:.1f}), R2 = {ols.rsquared:.3f}")
    print(f"ADF on spread: stat = {adf_stat:.2f}, p = {adf_p:.4f} -> {'cointegrated' if adf_p < 0.05 else 'NOT cointegrated'}")
    print(f"AR(1) phi = {phi:.4f}, half-life = {half_life:.1f} trading days")

    mu, sd = spread_f.mean(), spread_f.std()
    spread_t = test["copper"] - alpha - beta * test["gold"]
    z = (spread_t - mu) / sd
    pos, state = [], 0
    for zz in z:
        if state == 0 and zz > 1.75:
            state = -1                         # spread rich: short copper, long beta x gold
        elif state == 0 and zz < -1.75:
            state = 1
        elif state != 0 and (abs(zz) < 0.25 or abs(zz) > 4):
            state = 0
        pos.append(state)
    pos = pd.Series(pos, index=z.index).shift(1).fillna(0)
    ret = test.diff().fillna(0)                                  # log returns
    gross = 1 + abs(beta)
    leg = pos * (ret["copper"] - beta * ret["gold"]) / gross      # per unit of gross capital
    costs = pos.diff().abs().fillna(0) * 2 * 0.0005
    pnl = leg - costs
    eq = pnl.cumsum()
    n_trades = int(((pos.diff().fillna(0) != 0) & (pos != 0)).sum())
    print(f"\nOut-of-sample ({test.index[0].date()} -> {test.index[-1].date()}):")
    print(f"  trades {n_trades}, return {eq.iloc[-1]:.2%}, Sharpe {pnl.mean() / pnl.std() * np.sqrt(252):.2f}, "
          f"max DD {(eq - eq.cummax()).min():.2%}")
    pd.DataFrame({"z": z, "position": pos, "equity": eq}).round(5).to_csv(OUT / "backtest.csv")

    fig, ax = plt.subplots(2, 1, figsize=(11, 6.5), sharex=True)
    ax[0].plot(z.index, z, lw=0.8)
    for y, c in ((1.75, "red"), (-1.75, "red"), (0.25, "grey"), (-0.25, "grey")):
        ax[0].axhline(y, ls="--", color=c, lw=0.7)
    ax[0].set(title=f"Copper-gold spread z-score (beta={beta:.2f}, half-life {half_life:.0f}d)")
    ax[1].plot(eq.index, eq * 100, color="tab:green")
    ax[1].set(title="Out-of-sample cumulative return (%)")
    fig.tight_layout()
    fig.savefig(OUT / "spread_backtest.png", dpi=130)


if __name__ == "__main__":
    main()
