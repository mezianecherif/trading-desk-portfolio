"""Forward-curve maths for the commodity spread monitor.

Cost-of-carry model with a term structure of convenience yield and optional seasonality:
    F(T) = S * exp((r + u - y(T)) * T) * (1 + seasonal(T))
where r = funding rate, u = storage cost (as a yield), y(T) = convenience yield that decays
from y0 (front) to y_inf (back) with speed kappa.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

PRESETS = {
    # name: spot, unit, r, storage, y0, y_inf, kappa, seasonal amplitude, peak month (1-12)
    "Brent crude": dict(spot=78.0, unit="USD/bbl", r=0.045, u=0.02, y0=0.12, y_inf=0.05, kappa=1.2,
                        season=0.0, peak=1),
    "TTF natural gas": dict(spot=38.0, unit="EUR/MWh", r=0.03, u=0.05, y0=0.02, y_inf=0.06, kappa=0.8,
                            season=0.12, peak=1),
    "LME copper": dict(spot=9400.0, unit="USD/t", r=0.045, u=0.01, y0=0.03, y_inf=0.01, kappa=2.0,
                       season=0.0, peak=1),
    "Gold": dict(spot=2350.0, unit="USD/oz", r=0.045, u=0.002, y0=0.0, y_inf=0.0, kappa=1.0,
                 season=0.0, peak=1),
    "CBOT corn": dict(spot=450.0, unit="USc/bu", r=0.045, u=0.06, y0=0.02, y_inf=0.0, kappa=1.0,
                      season=0.04, peak=6),
}


def convenience_yield(t: np.ndarray, y0: float, y_inf: float, kappa: float) -> np.ndarray:
    """Average convenience yield up to t (closed form of an exponentially decaying spot yield)."""
    t = np.maximum(np.asarray(t, float), 1e-6)
    return y_inf + (y0 - y_inf) * (1 - np.exp(-kappa * t)) / (kappa * t)


def forward_curve(spot, r, u, y0, y_inf, kappa, season=0.0, peak=1, months=24,
                  start_month=1, **_) -> pd.DataFrame:
    """Monthly forward curve M1..M{months}."""
    m = np.arange(1, months + 1)
    t = m / 12.0
    cal_month = (start_month - 1 + m) % 12 + 1
    seas = season * np.cos(2 * np.pi * (cal_month - peak) / 12)
    fwd = spot * np.exp((r + u - convenience_yield(t, y0, y_inf, kappa)) * t) * (1 + seas)
    return pd.DataFrame({"contract": [f"M{i}" for i in m], "t_years": t,
                         "calendar_month": cal_month, "forward": fwd})


def structure_label(curve: pd.DataFrame, n: int = 6) -> str:
    f1, fn = curve["forward"].iloc[0], curve["forward"].iloc[min(n, len(curve)) - 1]
    if fn > f1 * 1.001:
        return "Contango"
    if fn < f1 * 0.999:
        return "Backwardation"
    return "Flat"


def calendar_spreads(curve: pd.DataFrame, pairs=((1, 2), (1, 3), (1, 6), (1, 12), (6, 12))) -> pd.DataFrame:
    f = curve.set_index("contract")["forward"]
    rows = []
    for a, b in pairs:
        if f"M{b}" in f:
            sp = f[f"M{a}"] - f[f"M{b}"]
            rows.append({"spread": f"M{a}-M{b}", "value": sp,
                         "structure": "backwardation" if sp > 0 else "contango"})
    return pd.DataFrame(rows)


def roll_yield(curve: pd.DataFrame) -> float:
    """Annualised roll yield of holding M2 until it becomes M1 (curve unchanged): (F2 - F1)/F2 * 12,
    sign flipped so that backwardation gives a positive roll for a long."""
    f1, f2 = curve["forward"].iloc[0], curve["forward"].iloc[1]
    return (f1 - f2) / f2 * 12


def roll_pnl(curve: pd.DataFrame, months: int = 12, lots: float = 1.0, lot_size: float = 1.0) -> pd.DataFrame:
    """Static-curve roll P&L of a long position held in M2 and rolled monthly.

    Each month the M2 contract rolls down the curve to the M1 price (curve shape unchanged,
    spot level unchanged), then is sold and M2 is bought again. P&L per month = F1 - F2."""
    f1, f2 = curve["forward"].iloc[0], curve["forward"].iloc[1]
    monthly = (f1 - f2) * lots * lot_size
    out = pd.DataFrame({"month": np.arange(1, months + 1)})
    out["pnl"] = monthly
    out["cum_pnl"] = out["pnl"].cumsum()
    return out
