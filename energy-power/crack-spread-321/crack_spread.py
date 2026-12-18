"""
3-2-1 crack spread: mean-reversion backtest.

Crack ($/bbl) = (2 x RBOB gasoline + 1 x ULSD heating oil, both converted from $/gal x 42) - 3 x WTI, / 3.
The refining margin is mean-reverting around a seasonal level. Strategy:
  * rolling z-score of the crack over a 60-day window (computed only on past data),
  * enter long the crack when z < -entry, short when z > +entry, exit at |z| < exit,
  * the position decided at the close of day t is held from t+1 (no look-ahead bias),
  * cost of 4 legs x $0.02/bbl per round-trip.
Reported: Sharpe, hit rate, max drawdown, number of trades.

Prices are simulated (cointegrated WTI / RBOB / ULSD with seasonality). Usage: python crack_spread.py
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

OUT = Path(__file__).parent / "output"
RNG = np.random.default_rng(42)


def simulate(n_days: int = 1500) -> pd.DataFrame:
    dates = pd.bdate_range("2019-01-02", periods=n_days)
    wti = 60 * np.exp(np.cumsum(RNG.normal(0, 0.022, n_days)))
    doy = dates.day_of_year.values
    season = 4.0 * np.sin(2 * np.pi * (doy - 60) / 365)                  # summer driving season
    margin = np.zeros(n_days)
    margin[0] = 22
    for t in range(1, n_days):                                           # OU margin, half-life ~ 15d
        margin[t] = margin[t - 1] + 0.045 * (22 + season[t] - margin[t - 1]) + RNG.normal(0, 0.9)
    rbob = (wti + margin + 3 + RNG.normal(0, 0.4, n_days)) / 42          # $/gal
    ulsd = (wti + margin - 6 + RNG.normal(0, 0.4, n_days)) / 42
    return pd.DataFrame({"WTI": wti, "RBOB": rbob, "ULSD": ulsd}, index=dates)


def backtest(px: pd.DataFrame, window=60, entry=1.5, exit_=0.3, cost=0.08) -> pd.DataFrame:
    df = px.copy()
    df["crack"] = (2 * df["RBOB"] * 42 + df["ULSD"] * 42 - 3 * df["WTI"]) / 3
    mu = df["crack"].rolling(window).mean()
    sd = df["crack"].rolling(window).std()
    df["z"] = (df["crack"] - mu) / sd

    pos, state = np.zeros(len(df)), 0
    for i, z in enumerate(df["z"].values):
        if np.isnan(z):
            continue
        if state == 0 and z > entry:
            state = -1
        elif state == 0 and z < -entry:
            state = 1
        elif state != 0 and abs(z) < exit_:
            state = 0
        pos[i] = state
    df["signal"] = pos
    df["position"] = df["signal"].shift(1).fillna(0)                      # trade next day
    trades = df["position"].diff().abs().fillna(0)
    df["pnl"] = df["position"] * df["crack"].diff().fillna(0) - trades * cost / 2
    df["equity"] = df["pnl"].cumsum()
    return df


def stats(df: pd.DataFrame) -> dict:
    daily = df["pnl"]
    active = daily[df["position"] != 0]
    entries = (df["position"].diff().fillna(0) != 0) & (df["position"] != 0)
    trade_id = entries.cumsum()[df["position"] != 0]
    per_trade = active.groupby(trade_id).sum()
    dd = df["equity"] - df["equity"].cummax()
    return {
        "Sharpe (ann.)": daily.mean() / daily.std() * np.sqrt(252),
        "Total P&L $/bbl": daily.sum(),
        "Trades": int(len(per_trade)),
        "Hit rate %": 100 * (per_trade > 0).mean(),
        "Avg P&L / trade $/bbl": per_trade.mean(),
        "Max drawdown $/bbl": dd.min(),
        "Time in market %": 100 * (df["position"] != 0).mean(),
    }


def main() -> None:
    OUT.mkdir(exist_ok=True)
    df = backtest(simulate())
    s = stats(df)
    print("3-2-1 crack spread mean reversion (60d z-score, entry 1.5 / exit 0.3)")
    for k, v in s.items():
        print(f"  {k:>24}: {v:,.2f}")

    # robustness: grid of entry thresholds
    grid = pd.DataFrame([{"entry": e, **stats(backtest(df[['WTI', 'RBOB', 'ULSD']], entry=e))}
                         for e in (1.0, 1.25, 1.5, 2.0, 2.5)])
    print("\nSensitivity to entry threshold\n", grid[["entry", "Sharpe (ann.)", "Trades", "Hit rate %"]].round(2).to_string(index=False))
    pd.DataFrame([s]).round(3).to_csv(OUT / "stats.csv", index=False)

    fig, ax = plt.subplots(3, 1, figsize=(11, 8), sharex=True)
    ax[0].plot(df.index, df["crack"], lw=0.8)
    ax[0].set(title="3-2-1 crack spread ($/bbl)")
    ax[1].plot(df.index, df["z"], lw=0.8, color="tab:purple")
    for y in (1.5, -1.5):
        ax[1].axhline(y, ls="--", color="grey", lw=0.7)
    ax[1].set(title="60-day rolling z-score")
    ax[2].plot(df.index, df["equity"], color="tab:green")
    ax[2].set(title="Cumulative P&L ($/bbl, after costs)")
    fig.tight_layout()
    fig.savefig(OUT / "backtest.png", dpi=130)


if __name__ == "__main__":
    main()
