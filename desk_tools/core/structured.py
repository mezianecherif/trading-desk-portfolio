"""Structured-product pricing: Black-Scholes vanillas and Monte Carlo for path-dependent notes.

Products (per 100 notional, single underlying, GBM under Q, continuous dividend yield q):
- Barrier Reverse Convertible (BRC): fixed coupon, capital at risk if the barrier is hit
  (European barrier observed at maturity, or American daily barrier).
- Autocall (Athena): on each observation date, if S >= autocall level, redeem 100 + accrued coupon.
  At maturity, capital protected above the barrier, else 100 * S_T / S_0.
- Phoenix: conditional coupon paid when S >= coupon barrier (with optional memory),
  autocall feature and capital barrier at maturity.
Greeks by bump-and-reprice with common random numbers (stable finite differences).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.stats import norm


# --------------------------------------------------------------------------- vanillas
def bs_price(S, K, T, r, q, sigma, kind="call"):
    if T <= 0 or sigma <= 0:
        intrinsic = max(S - K, 0) if kind == "call" else max(K - S, 0)
        return float(intrinsic)
    d1 = (np.log(S / K) + (r - q + 0.5 * sigma ** 2) * T) / (sigma * np.sqrt(T))
    d2 = d1 - sigma * np.sqrt(T)
    if kind == "call":
        return float(S * np.exp(-q * T) * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2))
    return float(K * np.exp(-r * T) * norm.cdf(-d2) - S * np.exp(-q * T) * norm.cdf(-d1))


def bs_greeks(S, K, T, r, q, sigma, kind="call") -> dict:
    d1 = (np.log(S / K) + (r - q + 0.5 * sigma ** 2) * T) / (sigma * np.sqrt(T))
    pdf = norm.pdf(d1)
    delta = np.exp(-q * T) * (norm.cdf(d1) if kind == "call" else norm.cdf(d1) - 1)
    gamma = np.exp(-q * T) * pdf / (S * sigma * np.sqrt(T))
    vega = S * np.exp(-q * T) * pdf * np.sqrt(T) / 100          # per 1 vol point
    return {"delta": float(delta), "gamma": float(gamma), "vega": float(vega)}


# --------------------------------------------------------------------------- Monte Carlo
@dataclass
class Market:
    spot: float = 100.0
    r: float = 0.03
    q: float = 0.02
    sigma: float = 0.22


@dataclass
class Note:
    kind: str = "Autocall"          # "Autocall", "Phoenix", "BRC"
    maturity: float = 3.0           # years
    obs_per_year: int = 1           # autocall / coupon observations per year
    coupon: float = 0.08            # p.a. (Autocall: accrued snowball; Phoenix: per year, paid per obs)
    autocall_level: float = 1.00    # x S0
    coupon_barrier: float = 0.70    # Phoenix
    capital_barrier: float = 0.60   # x S0
    memory: bool = True             # Phoenix memory coupon
    american_barrier: bool = False  # BRC: daily monitoring


def simulate_paths(m: Market, T: float, steps: int, n_paths: int, seed: int = 7) -> np.ndarray:
    """Antithetic GBM paths, shape (n_paths, steps + 1), normalised to S0 = 1."""
    rng = np.random.default_rng(seed)
    dt = T / steps
    z = rng.standard_normal((n_paths // 2, steps))
    z = np.vstack([z, -z])
    inc = (m.r - m.q - 0.5 * m.sigma ** 2) * dt + m.sigma * np.sqrt(dt) * z
    return np.hstack([np.ones((z.shape[0], 1)), np.exp(np.cumsum(inc, axis=1))])


def price_note(note: Note, m: Market, n_paths: int = 40_000, seed: int = 7) -> dict:
    # daily steps only when the barrier is monitored continuously (American BRC)
    steps_per_obs = max(1, round(252 / note.obs_per_year)) if note.american_barrier else 1
    n_obs = max(1, int(round(note.maturity * note.obs_per_year)))
    steps = n_obs * steps_per_obs
    paths = simulate_paths(m, note.maturity, steps, n_paths, seed)
    obs_idx = np.arange(1, n_obs + 1) * steps_per_obs
    obs_t = obs_idx / steps * note.maturity
    disc = np.exp(-m.r * obs_t)
    S_obs = paths[:, obs_idx]
    ST = paths[:, -1]
    pv = np.zeros(paths.shape[0])
    alive = np.ones(paths.shape[0], bool)
    call_prob = np.zeros(n_obs)

    if note.kind == "BRC":
        hit = (paths.min(axis=1) <= note.capital_barrier) if note.american_barrier \
            else (ST <= note.capital_barrier)
        cpn = note.coupon / note.obs_per_year * 100
        pv += cpn * disc.sum()
        redemption = np.where(hit & (ST < 1.0), 100 * ST, 100.0)
        pv += redemption * disc[-1]
        return {"price": float(pv.mean()), "std_err": float(pv.std() / np.sqrt(len(pv))),
                "autocall_prob": [], "obs_times": obs_t.tolist(),
                "prob_capital_loss": float(np.mean(hit & (ST < 1.0)))}

    missed = np.zeros(paths.shape[0])
    for i in range(n_obs):
        s = S_obs[:, i]
        if note.kind == "Phoenix":
            pay = alive & (s >= note.coupon_barrier)
            cpn = note.coupon / note.obs_per_year * 100
            amount = cpn * (1 + (missed if note.memory else 0))
            pv += np.where(pay, amount * disc[i], 0.0)
            missed = np.where(pay, 0, np.where(alive, missed + 1, missed))
        is_last = i == n_obs - 1
        called = alive & (s >= note.autocall_level) & (not is_last)
        if note.kind == "Autocall":
            pv += np.where(called, (100 + note.coupon * obs_t[i] * 100) * disc[i], 0.0)
        else:
            pv += np.where(called, 100 * disc[i], 0.0)
        call_prob[i] = called.mean()
        alive &= ~called

    # maturity for survivors
    final_cpn = note.coupon * note.maturity * 100 if note.kind == "Autocall" else 0.0
    at_par = ST >= note.autocall_level
    redemption = np.where(at_par, 100 + final_cpn,
                          np.where(ST >= note.capital_barrier, 100.0, 100 * ST))
    pv += np.where(alive, redemption * disc[-1], 0.0)
    return {"price": float(pv.mean()), "std_err": float(pv.std() / np.sqrt(len(pv))),
            "autocall_prob": call_prob.tolist(), "obs_times": obs_t.tolist(),
            "prob_capital_loss": float(np.mean(alive & (ST < note.capital_barrier)))}


def note_greeks(note: Note, m: Market, n_paths: int = 40_000) -> dict:
    """Delta / gamma (per 1 % spot move, in price points) and vega (per vol point)."""
    h = 0.01

    def px(**kw):
        mm = Market(**{**m.__dict__, **kw})
        return price_note(note, mm, n_paths=n_paths)["price"]

    # spot bump = scale the normalised barrier levels, equivalent to moving S0
    def px_spot(bump):
        n2 = Note(**{**note.__dict__,
                     "autocall_level": note.autocall_level / (1 + bump),
                     "coupon_barrier": note.coupon_barrier / (1 + bump),
                     "capital_barrier": note.capital_barrier / (1 + bump)})
        return price_note(n2, m, n_paths=n_paths)["price"]

    p0, pu, pd_ = px_spot(0.0), px_spot(h), px_spot(-h)
    delta = (pu - pd_) / 2            # price points per +1 % spot
    gamma = (pu - 2 * p0 + pd_)       # change in delta per 1 % spot
    vega = (px(sigma=m.sigma + 0.01) - px(sigma=m.sigma - 0.01)) / 2
    return {"price": p0, "delta_1pct": delta, "gamma_1pct": gamma, "vega_1vol": vega}


def payoff_at_maturity(note: Note, s_grid: np.ndarray) -> np.ndarray:
    """Redemption at maturity (not autocalled before), per 100, as a function of S_T / S0."""
    if note.kind == "BRC":
        cpn = note.coupon * note.maturity * 100
        return np.where(s_grid <= note.capital_barrier, 100 * s_grid, 100.0) + cpn
    if note.kind == "Autocall":
        return np.where(s_grid >= note.autocall_level, 100 + note.coupon * note.maturity * 100,
                        np.where(s_grid >= note.capital_barrier, 100.0, 100 * s_grid))
    cpn = note.coupon / note.obs_per_year * 100
    return np.where(s_grid >= note.coupon_barrier, 100 + cpn,
                    np.where(s_grid >= note.capital_barrier, 100.0, 100 * s_grid))
