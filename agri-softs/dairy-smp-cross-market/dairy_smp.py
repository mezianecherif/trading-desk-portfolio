"""
Dairy: cross-market skimmed milk powder (SMP) spreads and option-implied volatility.

Three venues quote milk powder futures in different units/currencies:
  * EEX SMP        EUR / tonne
  * SGX SMP (NZX)  USD / tonne
  * CME NFDM       USD cents / lb  (non-fat dry milk, US equivalent of SMP)

Steps
1. Normalise every curve to USD/MT, converting EUR with the EURUSD *forward* for each
   delivery month (spot x (1 + r_usd t) / (1 + r_eur t)), not spot.
2. Filter stale settlements: a settle identical to the previous session's with zero volume
   is dropped (illiquid back months on EEX simply repeat the last settle).
3. Cross-market spreads (EU - Oceania, US - Oceania) by tenor with z-scores vs history.
4. Black-76 implied vol from option settlements: term structure and 25-delta skew.

Data are simulated. Usage: python dairy_smp.py
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.stats import norm

OUT = Path(__file__).parent / "output"
RNG = np.random.default_rng(5)
LB_PER_MT = 2204.62
EURUSD_SPOT, R_USD, R_EUR = 1.08, 0.043, 0.024


def eurusd_fwd(t: float) -> float:
    return EURUSD_SPOT * (1 + R_USD * t) / (1 + R_EUR * t)


def black76_call(F, K, T, v, r=R_USD):
    d1 = (np.log(F / K) + 0.5 * v * v * T) / (v * np.sqrt(T))
    return np.exp(-r * T) * (F * norm.cdf(d1) - K * norm.cdf(d1 - v * np.sqrt(T)))


def simulate_history(n=500, tenors=6) -> pd.DataFrame:
    """Daily settlements for 6 monthly tenors on 3 venues, with stale back-month prints on EEX."""
    dates = pd.bdate_range("2023-01-02", periods=n)
    common = np.cumsum(RNG.normal(0, 0.012, n))
    rows = []
    for k in range(1, tenors + 1):
        t = k / 12
        nz = 2700 * np.exp(common + 0.01 * k + np.cumsum(RNG.normal(0, 0.004, n)))
        eu_spread = 180 + np.cumsum(RNG.normal(0, 6, n)) * 0.3          # EU premium (USD), slow drift
        us_spread = -60 + np.cumsum(RNG.normal(0, 7, n)) * 0.3
        eex_eur = (nz + eu_spread) / eurusd_fwd(t)
        cme_c_lb = (nz + us_spread) / LB_PER_MT * 100
        vol_eex = RNG.poisson(8 / k, n)
        # stale prints: back months on EEX often repeat the previous settle with zero volume
        stale = (RNG.random(n) < 0.12 * k) & (vol_eex == 0)
        for i in np.where(stale)[0]:
            if i:
                eex_eur[i] = eex_eur[i - 1]
        for i, d in enumerate(dates):
            rows.append({"date": d, "tenor_m": k, "SGX_usd_mt": nz[i], "EEX_eur_mt": eex_eur[i],
                         "EEX_volume": vol_eex[i], "CME_c_lb": cme_c_lb[i]})
    return pd.DataFrame(rows)


def stale_mask(df: pd.DataFrame) -> pd.Series:
    df = df.sort_values(["tenor_m", "date"])
    same = df.groupby("tenor_m")["EEX_eur_mt"].diff().eq(0)
    return (same & df["EEX_volume"].eq(0)).reindex(df.index)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    h = simulate_history()
    h["t"] = h["tenor_m"] / 12
    h["EEX_usd_mt"] = h["EEX_eur_mt"] * h["t"].map(eurusd_fwd)
    h["CME_usd_mt"] = h["CME_c_lb"] / 100 * LB_PER_MT
    h["stale"] = stale_mask(h)
    print(f"Stale EEX prints removed: {h['stale'].sum()} of {len(h)} ({h['stale'].mean():.1%}), "
          f"by tenor: {h.groupby('tenor_m')['stale'].mean().mul(100).round(1).to_dict()}")
    clean = h[~h["stale"]].copy()
    clean["EU-NZ"] = clean["EEX_usd_mt"] - clean["SGX_usd_mt"]
    clean["US-NZ"] = clean["CME_usd_mt"] - clean["SGX_usd_mt"]

    last = clean["date"].max()
    rows = []
    for k, g in clean.groupby("tenor_m"):
        today = g[g["date"] == last]
        if today.empty:
            continue
        for s in ("EU-NZ", "US-NZ"):
            z = (today[s].iloc[0] - g[s].mean()) / g[s].std()
            rows.append({"tenor": f"M{k}", "spread": s, "USD/MT": today[s].iloc[0], "z-score": z})
    spreads = pd.DataFrame(rows)
    print("\nCross-market spreads on", last.date(), "\n", spreads.round(2).to_string(index=False))
    if (spreads["z-score"].abs() > 2).any():
        print("Signals |z|>2:", spreads.loc[spreads["z-score"].abs() > 2, ["tenor", "spread"]].values.tolist())

    # implied vol from simulated EEX option settlements (front 6 months, 5 strikes)
    curve = clean[clean["date"] == last].groupby("tenor_m")["EEX_usd_mt"].mean()
    iv_rows = []
    for k, F in curve.items():
        T = k / 12
        for m in (0.9, 0.95, 1.0, 1.05, 1.1):
            K = F * m
            true_v = 0.16 + 0.06 * np.exp(-2 * T) + 0.10 * (m - 1) ** 2 + 0.05 * (m - 1)   # call skew (supply shocks)
            px = black76_call(F, K, T, true_v + RNG.normal(0, 0.002))   # settlement noise
            iv = brentq(lambda v: black76_call(F, K, T, v) - px, 1e-3, 2)
            iv_rows.append({"tenor_m": k, "moneyness": m, "iv": iv})
    iv = pd.DataFrame(iv_rows).pivot(index="tenor_m", columns="moneyness", values="iv")
    print("\nEEX SMP implied vol (%)\n", (iv * 100).round(1).to_string())
    print("Skew (110% - 90%) by tenor (vol pts):", ((iv[1.1] - iv[0.9]) * 100).round(2).to_dict())
    spreads.round(3).to_csv(OUT / "spreads_today.csv", index=False)

    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
    front = clean[clean["tenor_m"] == 1].set_index("date")
    ax[0].plot(front.index, front["EU-NZ"], label="EEX - SGX")
    ax[0].plot(front.index, front["US-NZ"], label="CME NFDM - SGX")
    ax[0].axhline(0, color="black", lw=0.6)
    ax[0].set(title="Front-month cross-market spreads (USD/MT)")
    ax[0].legend()
    ax[1].plot(iv.index, iv[1.0] * 100, marker="o", label="ATM")
    ax[1].plot(iv.index, iv[0.9] * 100, marker="o", label="90%")
    ax[1].plot(iv.index, iv[1.1] * 100, marker="o", label="110%")
    ax[1].set(title="EEX SMP implied-vol term structure", xlabel="Tenor (months)", ylabel="%")
    ax[1].legend()
    fig.tight_layout()
    fig.savefig(OUT / "dairy_smp.png", dpi=130)


if __name__ == "__main__":
    main()
