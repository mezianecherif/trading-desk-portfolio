"""
Brent options: implied-volatility surface and Black-76 pricing / greeks.

1. Generate a synthetic ICE Brent options chain (expiries x strikes) from a realistic
   skew + term-structure model, with bid/ask noise.
2. Back out implied vols with Black-76 (Brent-Dekker root finder) from mid prices.
3. Build the surface (moneyness x expiry), interpolate bilinearly in (log-moneyness, sqrt T),
   and price an off-grid option with greeks (delta, gamma, vega, theta).

Usage: python vol_surface.py
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.interpolate import RegularGridInterpolator
from scipy.optimize import brentq
from scipy.stats import norm

OUT = Path(__file__).parent / "output"
RNG = np.random.default_rng(7)
R = 0.035   # USD discount rate


def black76(F, K, T, vol, r=R, call=True):
    d1 = (np.log(F / K) + 0.5 * vol**2 * T) / (vol * np.sqrt(T))
    d2 = d1 - vol * np.sqrt(T)
    df = np.exp(-r * T)
    if call:
        return df * (F * norm.cdf(d1) - K * norm.cdf(d2))
    return df * (K * norm.cdf(-d2) - F * norm.cdf(-d1))


def greeks(F, K, T, vol, r=R, call=True):
    d1 = (np.log(F / K) + 0.5 * vol**2 * T) / (vol * np.sqrt(T))
    df = np.exp(-r * T)
    delta = df * (norm.cdf(d1) if call else norm.cdf(d1) - 1)
    gamma = df * norm.pdf(d1) / (F * vol * np.sqrt(T))
    vega = df * F * norm.pdf(d1) * np.sqrt(T) / 100            # per vol point
    theta = black76(F, K, T - 1 / 365, vol, r, call) - black76(F, K, T, vol, r, call)
    return {"delta": delta, "gamma": gamma, "vega": vega, "theta/day": theta}


def implied_vol(price, F, K, T, call):
    intrinsic = np.exp(-R * T) * max((F - K) if call else (K - F), 0)
    if price <= intrinsic + 1e-8:
        return np.nan
    return brentq(lambda v: black76(F, K, T, v, call=call) - price, 1e-4, 3.0)


def true_vol(k, T):
    """Put skew (oil crash risk), mild smile, downward-sloping term structure."""
    atm = 0.24 + 0.10 * np.exp(-3 * T)
    return atm - 0.18 * k * np.exp(-0.8 * T) + 0.35 * k**2


def main() -> None:
    OUT.mkdir(exist_ok=True)
    expiries = np.array([1 / 12, 2 / 12, 3 / 12, 6 / 12, 9 / 12, 1.0])
    futures = 74.0 - 2.2 * expiries                    # backwardated futures strip
    moneyness = np.array([0.8, 0.85, 0.9, 0.95, 1.0, 1.05, 1.1, 1.15, 1.2])

    rows = []
    for T, F in zip(expiries, futures):
        for m in moneyness:
            K = round(F * m * 2) / 2
            call = K >= F                              # OTM options only, like the market
            mid = black76(F, K, T, true_vol(np.log(K / F), T), call=call)
            spread = max(0.02, 0.03 * mid)
            quote = mid + RNG.uniform(-spread / 2, spread / 2)
            rows.append({"T": T, "F": F, "K": K, "type": "C" if call else "P", "mid": quote,
                         "iv": implied_vol(quote, F, K, T, call)})
    chain = pd.DataFrame(rows).dropna()
    chain["log_m"] = np.log(chain["K"] / chain["F"])
    chain.round(4).to_csv(OUT / "chain_with_iv.csv", index=False)

    # surface on a regular grid in (log-moneyness, sqrt(T)), bilinear interpolation
    grid_k = np.linspace(-0.2, 0.18, 9)
    surf = np.array([np.interp(grid_k, g["log_m"], g["iv"]) for _, g in chain.groupby("T")])
    interp = RegularGridInterpolator((np.sqrt(expiries), grid_k), surf)

    T_q, K_q = 0.4, 70.0
    F_q = float(np.interp(T_q, expiries, futures))
    vol_q = float(interp([[np.sqrt(T_q), np.log(K_q / F_q)]])[0])
    px = black76(F_q, K_q, T_q, vol_q, call=False)
    print(f"Off-grid put  K={K_q}  T={T_q}y  F={F_q:.2f}  interpolated vol={vol_q:.2%}  price=${px:.3f}")
    for k, v in greeks(F_q, K_q, T_q, vol_q, call=False).items():
        print(f"  {k:>9}: {v:.4f}")

    skew = chain.groupby("T").apply(
        lambda g: np.interp(-0.1, g["log_m"], g["iv"]) - np.interp(0.1, g["log_m"], g["iv"]), include_groups=False)
    print("\n90/110 risk-reversal (put vol - call vol) by expiry:\n", (skew * 100).round(2).to_string())

    fig = plt.figure(figsize=(12, 4.5))
    ax = fig.add_subplot(1, 2, 1, projection="3d")
    KK, TT = np.meshgrid(grid_k, expiries)
    ax.plot_surface(KK, TT, surf * 100, cmap="viridis", alpha=0.9)
    ax.set(xlabel="log(K/F)", ylabel="T (y)", zlabel="IV %", title="Brent implied-vol surface")
    ax2 = fig.add_subplot(1, 2, 2)
    for T, g in chain.groupby("T"):
        ax2.plot(g["log_m"], g["iv"] * 100, marker="o", ms=3, label=f"{T*12:.0f}M")
    ax2.set(xlabel="log(K/F)", ylabel="IV %", title="Skew by expiry")
    ax2.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "vol_surface.png", dpi=130)


if __name__ == "__main__":
    main()
