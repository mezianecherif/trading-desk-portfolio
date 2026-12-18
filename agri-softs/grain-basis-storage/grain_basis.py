"""
Corn basis seasonality and the storage (cash-and-carry) trade.

Basis = local cash price - nearby CBOT futures (cents/bushel). At harvest (Oct-Nov) country
elevators are flooded with grain, so the basis is weakest; it typically strengthens into
spring/summer. A merchant with storage can:
  buy cash corn at harvest + sell deferred futures (July)   -> locks the futures spread
  hold the grain, then sell cash + buy back futures in spring
P&L = basis appreciation + futures carry (July - Dec spread) - storage - interest - shrink.

1. Simulate 15 seasons of daily basis with seasonality and season-specific shocks.
2. Average seasonal profile and percentiles by week of the marketing year.
3. Backtest: enter Oct 20 each year, exit on Jun 15; win rate and net capture per bushel.

Usage: python grain_basis.py
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

OUT = Path(__file__).parent / "output"
RNG = np.random.default_rng(21)
STORAGE_C_BU_MONTH = 1.5      # variable cost of own elevator space, cents/bu/month
RATE = 0.05                   # financing of the cash grain
SHRINK = 0.005                # 0.5% quality / moisture shrink


def simulate(seasons=range(2010, 2025)) -> pd.DataFrame:
    frames = []
    for y in seasons:
        dates = pd.bdate_range(f"{y}-09-01", f"{y + 1}-08-31")
        doy = (dates - pd.Timestamp(f"{y}-09-01")).days.values
        seasonal = -32 + 22 * (1 - np.cos(2 * np.pi * (doy - 55) / 365)) / 2   # trough late Oct
        crop_shock = RNG.normal(0, 8)                                         # big/small crop year
        noise = np.zeros(len(dates))
        for i in range(1, len(dates)):                                         # local supply/demand, OU
            noise[i] = 0.97 * noise[i - 1] + RNG.normal(0, 1.3)
        basis = seasonal + crop_shock * np.linspace(1, 0.3, len(dates)) + noise
        fut = 450 * np.exp(np.cumsum(RNG.normal(0, 0.012, len(dates))))      # cents/bu
        carry = RNG.uniform(6, 22)                                            # July - Dec spread at entry
        frames.append(pd.DataFrame({"season": y, "date": dates, "doy": doy, "basis": basis,
                                    "futures": fut, "jul_dec_carry": carry}))
    return pd.concat(frames, ignore_index=True)


def storage_trade(df: pd.DataFrame) -> pd.DataFrame:
    res = []
    for y, g in df.groupby("season"):
        g = g.set_index("date")
        entry = g.loc[g.index >= f"{y}-10-20"].iloc[0]
        exit_ = g.loc[g.index >= f"{y + 1}-06-15"].iloc[0]
        months = (exit_.name - entry.name).days / 30.4
        cash_in = entry["futures"] + entry["basis"]
        basis_gain = exit_["basis"] - entry["basis"]
        carry = entry["jul_dec_carry"]                       # captured by rolling the hedge Dec -> Jul
        costs = STORAGE_C_BU_MONTH * months + cash_in * RATE * months / 12 + cash_in * SHRINK
        res.append({"season": f"{y}/{str(y + 1)[2:]}", "entry basis": entry["basis"], "exit basis": exit_["basis"],
                    "basis gain": basis_gain, "futures carry": carry, "costs": costs,
                    "net c/bu": basis_gain + carry - costs})
    return pd.DataFrame(res)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    df = simulate()
    df["week"] = df["doy"] // 7
    prof = df.groupby("week")["basis"].describe(percentiles=[0.1, 0.5, 0.9])
    trough, peak = prof["50%"].idxmin(), prof["50%"].idxmax()
    print(f"Median basis trough: week {trough} of the marketing year ({prof['50%'].min():.1f} c/bu), "
          f"peak: week {peak} ({prof['50%'].max():.1f} c/bu)")

    t = storage_trade(df)
    print("\nStorage trade (enter Oct 20, exit Jun 15)\n", t.round(1).to_string(index=False))
    print(f"\nWin rate {100 * (t['net c/bu'] > 0).mean():.0f}% | avg net capture {t['net c/bu'].mean():.1f} c/bu "
          f"| worst {t['net c/bu'].min():.1f} | on 500k bu: ${t['net c/bu'].mean() * 5000:,.0f}/season")
    t.round(2).to_csv(OUT / "storage_trade.csv", index=False)

    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
    ax[0].fill_between(prof.index, prof["10%"], prof["90%"], alpha=0.25, label="10-90%")
    ax[0].plot(prof.index, prof["50%"], label="median")
    ax[0].set(title="Corn basis by week (Sep = week 0)", xlabel="week", ylabel="c/bu")
    ax[0].legend()
    colors = ["tab:green" if v > 0 else "tab:red" for v in t["net c/bu"]]
    ax[1].bar(t["season"], t["net c/bu"], color=colors)
    ax[1].tick_params(axis="x", rotation=60)
    ax[1].set(title="Storage trade net capture (c/bu)")
    fig.tight_layout()
    fig.savefig(OUT / "grain_basis.png", dpi=130)


if __name__ == "__main__":
    main()
