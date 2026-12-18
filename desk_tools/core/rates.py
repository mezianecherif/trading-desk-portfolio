"""Fixed-income maths for the DV01 hedger: bond pricing, risk measures, futures hedge ratios.

Conventions: annual coupons (EGB style), yields in decimal, prices per 100 nominal.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Bond:
    name: str
    coupon: float        # annual coupon, decimal (0.025 = 2.5 %)
    maturity: float      # years to maturity
    yld: float           # yield to maturity, decimal
    notional: float      # face value held (EUR); negative = short

    def cashflows(self) -> tuple[np.ndarray, np.ndarray]:
        """Times and cash flows per 100 nominal (first coupon may be a stub)."""
        n = int(np.ceil(self.maturity - 1e-9))
        times = self.maturity - np.arange(n)[::-1]          # ..., T-1, T
        cfs = np.full(n, self.coupon * 100.0)
        cfs[-1] += 100.0
        return times, cfs


def dirty_price(bond: Bond, yld: float | None = None) -> float:
    y = bond.yld if yld is None else yld
    t, cf = bond.cashflows()
    return float(np.sum(cf / (1 + y) ** t))


def risk(bond: Bond) -> dict:
    """Price, modified duration, convexity and DV01 (EUR for the position, per +1bp)."""
    y = bond.yld
    t, cf = bond.cashflows()
    disc = cf / (1 + y) ** t
    price = disc.sum()
    macaulay = np.sum(t * disc) / price
    mod_dur = macaulay / (1 + y)
    convexity = np.sum(cf * t * (t + 1) / (1 + y) ** (t + 2)) / price
    dv01 = mod_dur * price / 100 * 1e-4 * bond.notional        # EUR per 1bp, position
    return {"price": price, "macaulay": macaulay, "mod_duration": mod_dur,
            "convexity": convexity, "dv01": dv01}


def conversion_factor(coupon: float, maturity: float, notional_coupon: float = 0.06) -> float:
    """Eurex-style conversion factor (simplified: annual coupon, whole years + stub)."""
    b = Bond("ctd", coupon, maturity, notional_coupon, 100)
    return dirty_price(b) / 100


@dataclass
class Future:
    name: str            # e.g. "FGBL (Bund)"
    ctd_coupon: float
    ctd_maturity: float
    ctd_yield: float
    contract_size: float = 100_000.0

    def cf(self) -> float:
        return conversion_factor(self.ctd_coupon, self.ctd_maturity)

    def dv01(self) -> float:
        """DV01 of one contract (EUR / bp) = DV01(CTD for 100k nominal) / CF."""
        ctd = Bond("ctd", self.ctd_coupon, self.ctd_maturity, self.ctd_yield, self.contract_size)
        return risk(ctd)["dv01"] / self.cf()

    def price_change(self, dy: float) -> float:
        """Full-revaluation P&L of one long contract for a parallel yield move dy (decimal)."""
        ctd = Bond("ctd", self.ctd_coupon, self.ctd_maturity, self.ctd_yield, self.contract_size)
        p0, p1 = dirty_price(ctd), dirty_price(ctd, self.ctd_yield + dy)
        return (p1 - p0) / 100 * self.contract_size / self.cf()


EUREX_FUTURES = {
    "FGBS (Schatz, 2Y)": Future("FGBS (Schatz, 2Y)", 0.025, 1.9, 0.0215),
    "FGBM (Bobl, 5Y)": Future("FGBM (Bobl, 5Y)", 0.025, 4.6, 0.0225),
    "FGBL (Bund, 10Y)": Future("FGBL (Bund, 10Y)", 0.026, 9.3, 0.0255),
    "FGBX (Buxl, 30Y)": Future("FGBX (Buxl, 30Y)", 0.025, 29.0, 0.0290),
}


def hedge_contracts(portfolio_dv01: float, fut: Future) -> float:
    """Number of contracts that neutralises the DV01 (negative = sell futures)."""
    return -portfolio_dv01 / fut.dv01()


def shock_table(bonds: list[Bond], fut: Future, n_contracts: float,
                shocks_bp=(-50, -25, -10, 10, 25, 50)) -> list[dict]:
    """Full revaluation of the portfolio and of the futures hedge for parallel shocks."""
    rows = []
    for s in shocks_bp:
        dy = s * 1e-4
        port = sum((dirty_price(b, b.yld + dy) - dirty_price(b)) / 100 * b.notional for b in bonds)
        hedge = n_contracts * fut.price_change(dy)
        rows.append({"shock_bp": s, "portfolio_pnl": port, "hedge_pnl": hedge, "net_pnl": port + hedge})
    return rows
