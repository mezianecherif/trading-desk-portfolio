"""
EGB duration & convexity hedging with Eurex futures.

A long portfolio of German Bunds / French OATs / Italian BTPs is DV01-hedged with Schatz,
Bobl and Bund futures (bucketed: each future hedges the bonds closest to its CTD maturity).
The hedge is then stress-tested under parallel, steepener and flattener shocks, and the
residual (convexity + cross-country spread / basis risk) is decomposed.

Bond and futures data are illustrative. Usage: python hedge.py
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

OUT = Path(__file__).parent / "output"


@dataclass
class Bond:
    name: str
    coupon: float      # % annual
    maturity: float    # years
    yld: float         # % annual
    notional: float    # EUR face

    def price(self, dy_bp: float = 0.0) -> float:
        y = (self.yld + dy_bp / 100) / 100
        t = np.arange(self.maturity - np.floor(self.maturity), self.maturity + 1e-9, 1.0)
        t = t[t > 0]
        cfs = np.full(len(t), self.coupon)
        cfs[-1] += 100
        return float(np.sum(cfs / (1 + y) ** t))

    def dv01(self) -> float:                       # EUR per bp, position
        return (self.price(-1) - self.price(1)) / 2 * self.notional / 100

    def convexity(self) -> float:
        p0, up, dn = self.price(), self.price(1), self.price(-1)
        return (up + dn - 2 * p0) / (p0 * 1e-8)


@dataclass
class Future:
    name: str
    ctd: Bond          # notional 100k
    cf: float
    contract: float = 100_000

    def dv01(self) -> float:                       # EUR per bp per contract
        return self.ctd.dv01() / self.cf * self.contract / self.ctd.notional


PORTFOLIO = [
    Bond("DBR 2.2% 2028", 2.2, 2.2, 2.05, 25e6),
    Bond("OBL 2.4% 2030", 2.4, 4.6, 2.20, 20e6),
    Bond("FRTR 3.0% 2033", 3.0, 7.4, 3.05, 15e6),
    Bond("DBR 2.6% 2035", 2.6, 9.6, 2.65, 30e6),
    Bond("BTPS 3.85% 2035", 3.85, 9.9, 3.55, 10e6),
]
COUNTRY_BETA = {"DBR": 1.00, "OBL": 1.00, "FRTR": 1.08, "BTPS": 1.25}  # yield beta to Bunds

FUTURES = {
    "FGBS": Future("Schatz", Bond("CTD", 1.7, 1.9, 2.00, 100_000), 0.9415),
    "FGBM": Future("Bobl", Bond("CTD", 2.1, 4.4, 2.18, 100_000), 0.8642),
    "FGBL": Future("Bund", Bond("CTD", 2.5, 9.3, 2.62, 100_000), 0.7268),
}


def bucket(b: Bond) -> str:
    return "FGBS" if b.maturity < 3.5 else "FGBM" if b.maturity < 6.5 else "FGBL"


def shock(maturity: float, kind: str, size: float) -> float:
    """Yield change in bp at a maturity. Steepener: 2y -size/2 .. 10y +size/2, pivot at 5y."""
    if kind == "parallel":
        return size
    slope = (np.clip(maturity, 2, 10) - 6) / 8 * size
    return slope if kind == "steepener" else -slope


def main() -> None:
    OUT.mkdir(exist_ok=True)
    rows = []
    for b in PORTFOLIO:
        beta = COUNTRY_BETA[b.name.split()[0]]
        rows.append({"bond": b.name, "bucket": bucket(b), "DV01 €/bp": b.dv01(),
                     "beta-adj DV01": b.dv01() * beta, "convexity": b.convexity()})
    port = pd.DataFrame(rows)

    hedge = port.groupby("bucket")["beta-adj DV01"].sum().to_frame("bucket DV01")
    hedge["fut DV01/contract"] = [FUTURES[k].dv01() for k in hedge.index]
    hedge["contracts (sell)"] = -np.round(hedge["bucket DV01"] / hedge["fut DV01/contract"])
    print("Portfolio\n", port.round(1).to_string(index=False))
    print("\nHedge\n", hedge.round(1).to_string())
    n = hedge["contracts (sell)"].to_dict()

    scenarios = [(k, s) for k in ("parallel", "steepener", "flattener") for s in (-50, -25, 25, 50)]
    res = []
    for kind, size in scenarios:
        # Bund-curve shock; non-German bonds move by beta * shock + a spread noise term
        bond_pnl = 0.0
        for b in PORTFOLIO:
            beta = COUNTRY_BETA[b.name.split()[0]]
            dy = shock(b.maturity, kind, size) * beta
            bond_pnl += (b.price(dy) - b.price()) * b.notional / 100
        fut_pnl = sum(
            n[k] * (f.ctd.price(shock(f.ctd.maturity, kind, size)) - f.ctd.price()) / f.cf * f.contract / 100
            for k, f in FUTURES.items()
        )
        res.append({"scenario": f"{kind} {size:+d}bp", "bonds €": bond_pnl, "futures €": fut_pnl,
                    "net €": bond_pnl + fut_pnl, "hedge eff. %": 100 * (1 - abs(bond_pnl + fut_pnl) / abs(bond_pnl))})
    res = pd.DataFrame(res)
    print("\nStress test\n", res.round(0).to_string(index=False))

    # basis risk: BTP-Bund spread widens 25bp with Bunds unchanged
    spread_pnl = sum((b.price(25) - b.price()) * b.notional / 100 for b in PORTFOLIO if b.name.startswith("BTPS"))
    print(f"\nUnhedged spread risk, BTP-Bund +25bp: €{spread_pnl:,.0f} (futures do not hedge it)")
    res.round(0).to_csv(OUT / "stress_test.csv", index=False)

    fig, ax = plt.subplots(figsize=(10, 4.2))
    x = np.arange(len(res))
    ax.bar(x - 0.2, res["bonds €"] / 1e3, 0.4, label="Bonds")
    ax.bar(x + 0.2, res["net €"] / 1e3, 0.4, label="Net after hedge")
    ax.set_xticks(x, res["scenario"], rotation=45, ha="right")
    ax.set(ylabel="P&L (€k)", title="EGB portfolio: P&L before and after DV01 futures hedge")
    ax.axhline(0, color="black", lw=0.6)
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "stress_test.png", dpi=130)


if __name__ == "__main__":
    main()
