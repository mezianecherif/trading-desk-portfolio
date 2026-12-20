"""Implied volatility surface (SVI) and Monte Carlo delta-hedging of a short option.

1. Surface: raw-SVI total variance per expiry, w(k) = a + b (rho (k - m) + sqrt((k - m)^2 + s^2)),
   with k = ln(K / F). "Market" quotes are SVI plus bid-offer noise; we refit SVI per expiry and
   compare Black-Scholes prices at the fitted vol with the quotes.
2. Greeks: Black-Scholes delta, gamma, vega, theta.
3. Hedging: a market maker sells an option at implied vol, delta-hedges at a chosen frequency
   while the stock follows GBM at realised vol, and pays costs + slippage on each rebalance.
   The P&L splits into theta (earned) and gamma (paid): per step
       theta part  = 1/2 Gamma S^2 sigma_imp^2 dt
       gamma part  = -1/2 Gamma S^2 (dS/S)^2
   so the hedged P&L ~ 1/2 Gamma S^2 (sigma_imp^2 - sigma_realised^2) dt, minus costs.

Rates and dividends are set to zero in the simulator so the decomposition is exact up to
discretisation; the pricer keeps r and q.

    python vol_surface_hedging/vol.py
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.stats import norm

DAYS = 252
FREQ_STEPS_PER_DAY = {"hourly": 8, "daily": 1, "weekly": 0.2}


# --------------------------------------------------------------------------- #
# Black-Scholes
# --------------------------------------------------------------------------- #
def _d1d2(S, K, T, sigma, r=0.0, q=0.0):
    T = np.maximum(T, 1e-12)
    vol_t = sigma * np.sqrt(T)
    d1 = (np.log(S / K) + (r - q + 0.5 * sigma ** 2) * T) / vol_t
    return d1, d1 - vol_t


def bs_price(S, K, T, sigma, r=0.0, q=0.0, call=True):
    d1, d2 = _d1d2(S, K, T, sigma, r, q)
    if call:
        return S * np.exp(-q * T) * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2)
    return K * np.exp(-r * T) * norm.cdf(-d2) - S * np.exp(-q * T) * norm.cdf(-d1)


def greeks(S, K, T, sigma, r=0.0, q=0.0, call=True) -> dict:
    """Delta, gamma, vega (per vol point), theta (per calendar day)."""
    d1, d2 = _d1d2(S, K, T, sigma, r, q)
    pdf = norm.pdf(d1)
    disc_q, disc_r = np.exp(-q * T), np.exp(-r * T)
    delta = disc_q * (norm.cdf(d1) if call else norm.cdf(d1) - 1)
    gamma = disc_q * pdf / (S * sigma * np.sqrt(T))
    vega = S * disc_q * pdf * np.sqrt(T) / 100
    common = -S * disc_q * pdf * sigma / (2 * np.sqrt(T))
    if call:
        theta = common - r * K * disc_r * norm.cdf(d2) + q * S * disc_q * norm.cdf(d1)
    else:
        theta = common + r * K * disc_r * norm.cdf(-d2) - q * S * disc_q * norm.cdf(-d1)
    return {"delta": delta, "gamma": gamma, "vega": vega, "theta": theta / 365}


def implied_vol(price, S, K, T, r=0.0, q=0.0, call=True) -> float:
    lo, hi = 1e-4, 5.0
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if bs_price(S, K, T, mid, r, q, call) > price:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


# --------------------------------------------------------------------------- #
# SVI surface
# --------------------------------------------------------------------------- #
def svi_w(k, a, b, rho, m, s):
    return a + b * (rho * (k - m) + np.sqrt((k - m) ** 2 + s ** 2))


def svi_vol(k, T, params) -> np.ndarray:
    return np.sqrt(np.maximum(svi_w(k, *params), 1e-8) / T)


def true_params(T: float, atm_vol: float = 0.20, skew: float = -0.55, wings: float = 0.35,
                term_slope: float = 0.02) -> tuple:
    """Equity-like SVI parameters for maturity T: ATM vol rising slowly with T, put skew."""
    atm = atm_vol + term_slope * np.log1p(T)
    b = 0.1 * wings + 0.05 * np.sqrt(T)
    s = 0.15 + 0.1 * np.sqrt(T)
    a = atm ** 2 * T - b * s          # so that w(0) = atm^2 T (m = 0)
    return (a, b, skew, 0.0, s)


@dataclass
class SurfaceQuotes:
    quotes: pd.DataFrame     # expiry, T, strike, k, mkt_vol, mkt_price
    spot: float
    expiries: list[str]


def market_quotes(spot: float = 100.0, atm_vol: float = 0.20, skew: float = -0.55,
                  noise_vol_pts: float = 0.3, seed: int = 5) -> SurfaceQuotes:
    rng = np.random.default_rng(seed)
    exp = {"1M": 1 / 12, "2M": 2 / 12, "3M": 0.25, "6M": 0.5, "9M": 0.75, "1Y": 1.0, "2Y": 2.0}
    rows = []
    for name, T in exp.items():
        p = true_params(T, atm_vol, skew)
        width = 0.15 + 0.35 * np.sqrt(T)
        for K in np.round(spot * np.exp(np.linspace(-width, width * 0.8, 13)), 1):
            k = np.log(K / spot)
            vol = float(svi_vol(k, T, p)) + rng.normal(0, noise_vol_pts / 100)
            rows.append({"expiry": name, "T": T, "strike": K, "k": k, "mkt_vol": vol,
                         "mkt_price": float(bs_price(spot, K, T, vol, call=K >= spot)),
                         "type": "C" if K >= spot else "P"})
    return SurfaceQuotes(pd.DataFrame(rows), spot, list(exp))


def fit_svi(k: np.ndarray, vol: np.ndarray, T: float) -> tuple:
    w = vol ** 2 * T
    x0 = [w.min() * 0.9, 0.1, -0.3, 0.0, 0.2]
    res = least_squares(lambda p: svi_w(k, *p) - w, x0=x0,
                        bounds=([-1, 1e-4, -0.999, -1, 1e-3], [1, 5, 0.999, 1, 2]))
    return tuple(res.x)


def fit_surface(sq: SurfaceQuotes) -> tuple[dict, pd.DataFrame]:
    params, out = {}, []
    for name, g in sq.quotes.groupby("expiry", sort=False):
        T = g["T"].iloc[0]
        p = fit_svi(g["k"].values, g["mkt_vol"].values, T)
        params[name] = p
        g = g.copy()
        g["svi_vol"] = svi_vol(g["k"].values, T, p)
        g["model_price"] = [float(bs_price(sq.spot, K, T, v, call=t == "C"))
                            for K, v, t in zip(g.strike, g.svi_vol, g.type)]
        g["diff_price"] = g["model_price"] - g["mkt_price"]
        g["diff_vol_pts"] = (g["svi_vol"] - g["mkt_vol"]) * 100
        out.append(g)
    return params, pd.concat(out, ignore_index=True)


def surface_grid(params: dict, sq: SurfaceQuotes, n_k: int = 40) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(moneyness K/S, T, vol) grid for a 3D plot; linear in total variance between expiries."""
    Ts = np.array(sq.quotes.groupby("expiry", sort=False)["T"].first().values)
    ks = np.linspace(-0.30, 0.25, n_k)      # inside the quoted strike range of every expiry
    W = np.array([svi_w(ks, *params[e]) for e in sq.expiries])
    T_grid = np.linspace(Ts.min(), Ts.max(), 30)
    Wg = np.array([[np.interp(t, Ts, W[:, j]) for j in range(n_k)] for t in T_grid])
    return np.exp(ks), T_grid, np.sqrt(np.maximum(Wg, 1e-8) / T_grid[:, None])


# --------------------------------------------------------------------------- #
# Monte Carlo delta-hedging
# --------------------------------------------------------------------------- #
def simulate_hedge(S0: float = 100.0, K: float = 100.0, T: float = 1 / 12, sigma_imp: float = 0.20,
                   sigma_real: float = 0.20, freq: str = "daily", n_paths: int = 2000,
                   contracts: float = 1000.0, cost_bp: float = 1.0, slippage_bp: float = 0.5,
                   call: bool = True, seed: int = 11, fine_steps_per_day: int = 8) -> dict:
    """Short `contracts` options sold at sigma_imp, hedged at `freq`. The stock is simulated on an
    hourly grid in every case, so the three frequencies see the same paths (seed)."""
    rng = np.random.default_rng(seed)
    n_fine = int(round(T * DAYS * fine_steps_per_day))
    dt = T / n_fine
    z = rng.standard_normal((n_paths, n_fine))
    logS = np.log(S0) + np.cumsum(-0.5 * sigma_real ** 2 * dt + sigma_real * np.sqrt(dt) * z, axis=1)
    S = np.hstack([np.full((n_paths, 1), S0), np.exp(logS)])
    every = max(1, int(round(fine_steps_per_day / FREQ_STEPS_PER_DAY[freq])))
    idx = np.unique(np.r_[np.arange(0, n_fine, every), n_fine])
    Sh = S[:, idx]
    times = idx * dt
    premium = float(bs_price(S0, K, T, sigma_imp, call=call)) * contracts
    pnl_theta = np.zeros(n_paths)
    pnl_gamma = np.zeros(n_paths)
    costs = np.zeros(n_paths)
    hedge_pnl = np.zeros(n_paths)
    delta_prev = np.zeros(n_paths)
    cost_rate = (cost_bp + slippage_bp) / 1e4
    for j in range(len(idx) - 1):
        tau = T - times[j]
        g = greeks(Sh[:, j], K, tau, sigma_imp, call=call)
        delta = g["delta"] * contracts              # we are short options -> hold +delta stock
        costs += np.abs(delta - delta_prev) * Sh[:, j] * cost_rate
        dS = Sh[:, j + 1] - Sh[:, j]
        h = times[j + 1] - times[j]
        hedge_pnl += delta * dS
        gam = g["gamma"] * contracts
        pnl_theta += 0.5 * gam * Sh[:, j] ** 2 * sigma_imp ** 2 * h
        pnl_gamma -= 0.5 * gam * dS ** 2
        delta_prev = delta
    costs += np.abs(delta_prev) * Sh[:, -1] * cost_rate   # unwind the hedge at expiry
    payoff = (np.maximum(Sh[:, -1] - K, 0) if call else np.maximum(K - Sh[:, -1], 0)) * contracts
    total = premium - payoff + hedge_pnl - costs
    resid = total + costs - (pnl_theta + pnl_gamma)
    return {"total": total, "theta": pnl_theta, "gamma": pnl_gamma, "costs": costs,
            "residual": resid, "premium": premium, "rebalances": len(idx) - 1,
            "vega_pnl_expected": float(greeks(S0, K, T, sigma_imp, call=call)["vega"]) * contracts
            * (sigma_imp - sigma_real) * 100}


def hedge_summary(res: dict) -> dict:
    t = res["total"]
    return {"mean": float(t.mean()), "std": float(t.std()), "p5": float(np.percentile(t, 5)),
            "theta": float(res["theta"].mean()), "gamma": float(res["gamma"].mean()),
            "costs": float(res["costs"].mean()), "residual": float(res["residual"].mean()),
            "rebalances": res["rebalances"]}


def main() -> None:
    sq = market_quotes()
    params, fit = fit_surface(sq)
    print(f"SVI fit: RMSE {np.sqrt((fit.diff_vol_pts ** 2).mean()):.2f} vol pts, "
          f"max |price diff| {fit.diff_price.abs().max():.3f}")
    p3 = params["3M"]
    v90, v100, v110 = (float(svi_vol(np.log(x), 0.25, p3)) * 100 for x in (0.9, 1.0, 1.1))
    print(f"3M smile: 90% {v90:.1f} | ATM {v100:.1f} | 110% {v110:.1f} vol "
          f"(90-110 skew {v90 - v110:.1f} pts)")
    g = greeks(100, 100, 0.25, 0.20)
    print("3M ATM call greeks:", {k: round(float(v), 4) for k, v in g.items()})
    print("\nShort 1,000 1M ATM calls sold at 20 vol, realised 20 vol, 1 bp cost + 0.5 bp slippage:")
    for f in ("hourly", "daily", "weekly"):
        s = hedge_summary(simulate_hedge(freq=f))
        print(f"  {f:<7} rebal {s['rebalances']:>3}  mean {s['mean']:>8.1f}  std {s['std']:>7.1f}  "
              f"theta {s['theta']:>8.1f}  gamma {s['gamma']:>8.1f}  costs {s['costs']:>6.1f}")
    s = hedge_summary(simulate_hedge(sigma_real=0.25))
    print(f"\nRealised 25 vol vs sold at 20 (daily): mean P&L {s['mean']:.1f} "
          f"(vega x vol diff ~ {simulate_hedge(sigma_real=0.25)['vega_pnl_expected']:.1f})")


if __name__ == "__main__":
    main()
