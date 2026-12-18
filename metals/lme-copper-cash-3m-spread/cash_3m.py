"""
LME copper cash-to-3M spread: carry analysis and roll signal.

Theory (full carry): 3M - Cash = Cash x (r + storage) x 91/360  (contango ceiling).
Backwardation (Cash > 3M) signals physical tightness: the market pays to own metal now.

1. Simulate daily LME cash price, financing rate (SOFR) and an inventory-driven spread.
2. Compute the spread as a % of full carry: > 90% = "full contango", < 0 = backwardation.
3. Roll signal: LME stock flows are persistent (warrant cancellations come in waves), so a
   20-day drawdown in stocks predicts further tightening. Falling stocks -> borrow
   (long cash / short 3M); rising stocks -> lend (short cash / long 3M). Signal at t, held from t+1.

Usage: python cash_3m.py
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

OUT = Path(__file__).parent / "output"
RNG = np.random.default_rng(3)
STORAGE = 0.012   # warehouse rent + insurance, % per year of metal value


def simulate(n=1000) -> pd.DataFrame:
    dates = pd.bdate_range("2022-01-03", periods=n)
    cash = 9500 * np.exp(np.cumsum(RNG.normal(0, 0.014, n)))
    rate = np.clip(0.003 + np.concatenate([np.linspace(0, 0.05, 300), np.full(n - 300, 0.05)])
                   + RNG.normal(0, 0.0005, n), 0, None)
    inv, flow = np.zeros(n), 0.0
    inv[0] = 150
    for t in range(1, n):                                   # LME stocks (kt): persistent net flows
        flow = 0.92 * flow + RNG.normal(0, 0.9)              # (deliveries in / cancelled warrants out)
        inv[t] = max(20, inv[t - 1] + flow + 0.01 * (120 - inv[t - 1]))
    full_carry = cash * (rate + STORAGE) * 91 / 360
    tightness = np.clip((inv - 90) / 80, -1.5, 1)          # low stocks -> backwardation
    spread = full_carry * tightness + RNG.normal(0, 8, n)   # 3M - cash, $/t
    return pd.DataFrame({"cash": cash, "rate": rate, "stocks_kt": inv,
                         "full_carry": full_carry, "spread_3m_cash": spread}, index=dates)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    df = simulate()
    df["pct_full_carry"] = df["spread_3m_cash"] / df["full_carry"]
    df["structure"] = np.where(df["spread_3m_cash"] < 0, "backwardation", "contango")
    df["implied_rate"] = df["spread_3m_cash"] / df["cash"] * 360 / 91 - STORAGE

    # signal on 20-day stock change (kt): borrow when stocks draw, lend when they build
    d_stocks = df["stocks_kt"].diff(20)
    sig = np.select([d_stocks < -10, d_stocks > 10], [1, -1], 0)
    df["signal"] = pd.Series(sig, index=df.index).shift(1).fillna(0)
    # P&L of being long the cash-3M spread (cash - 3M) per tonne, daily
    df["pnl"] = df["signal"] * (-df["spread_3m_cash"].diff().fillna(0)) - df["signal"].diff().abs().fillna(0) * 2
    df["equity"] = df["pnl"].cumsum()

    print("LME copper cash-3M structure")
    print(df["structure"].value_counts(normalize=True).mul(100).round(1).to_string())
    print(f"\nCorrelation(stocks, spread) = {df['stocks_kt'].corr(df['spread_3m_cash']):.2f}")
    print(f"Average implied financing in contango: {df.loc[df.structure=='contango','implied_rate'].mean():.2%} "
          f"vs SOFR {df['rate'].mean():.2%}")
    daily = df["pnl"]
    print(f"Roll signal: P&L ${df['equity'].iloc[-1]:,.0f}/t, Sharpe {daily.mean()/daily.std()*np.sqrt(252):.2f}, "
          f"in market {100*(df['signal']!=0).mean():.0f}% of days")
    df.round(4).to_csv(OUT / "cash_3m.csv")

    fig, ax = plt.subplots(3, 1, figsize=(11, 8), sharex=True)
    ax[0].plot(df.index, df["spread_3m_cash"], lw=0.8, label="3M - cash")
    ax[0].plot(df.index, df["full_carry"], ls="--", label="full carry")
    ax[0].axhline(0, color="black", lw=0.6)
    ax[0].set(title="LME copper 3M - cash spread ($/t)")
    ax[0].legend()
    ax[1].plot(df.index, df["stocks_kt"], color="tab:brown")
    ax[1].set(title="LME stocks (kt)")
    ax[2].plot(df.index, df["equity"], color="tab:green")
    ax[2].set(title="Roll signal cumulative P&L ($/t)")
    fig.tight_layout()
    fig.savefig(OUT / "cash_3m.png", dpi=130)


if __name__ == "__main__":
    main()
