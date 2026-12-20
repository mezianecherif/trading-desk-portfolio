"""Power / gas / carbon desk: forward curves, clean spark & dark spreads, Winter-Summer backtest.

Forward curves are parametric (level + winter/summer seasonality + a slope), so every input is
a slider in the app. The calendar-spread history is simulated as a mean-reverting process
around a seasonal fair value; replace `simulate_spread_history` with real settlement prices
(EEX / ICE Endex) and the backtest code is unchanged.

    python commodities_spread_engine/spreads.py
"""
from __future__ import annotations

import numpy as np
import pandas as pd

DAYS = 252
MWH_PER_TONNE_COAL = 6.978          # API2 coal: 6,000 kcal/kg -> 6.978 MWh thermal per tonne

# Plant defaults (thermal efficiency, tCO2 per MWh *thermal* of fuel)
CCGT = {"efficiency": 0.55, "ef_thermal": 0.202}
COAL = {"efficiency": 0.38, "ef_thermal": 0.341}


def forward_curve(start: str = "2027-01", months: int = 24, level: float = 80.0,
                  winter_premium: float = 0.25, slope_per_year: float = -0.03,
                  peak_month: int = 1) -> pd.Series:
    """Monthly forward curve: level x (1 + seasonal) x (1 + slope * years).
    `winter_premium` is the peak-to-average uplift (0.25 = +25 % in the peak month)."""
    idx = pd.period_range(start, periods=months, freq="M")
    m = np.array([p.month for p in idx])
    years = np.arange(months) / 12
    season = winter_premium * np.cos(2 * np.pi * (m - peak_month) / 12)
    return pd.Series(level * (1 + season) * (1 + slope_per_year * years), index=idx.astype(str))


def default_curves(months: int = 24, **over) -> pd.DataFrame:
    """Power (EUR/MWh), TTF gas (EUR/MWh), EUA carbon (EUR/t), API2 coal (USD/t) + EURUSD."""
    p = dict(power_level=88.0, power_winter=0.22, gas_level=34.0, gas_winter=0.15,
             eua_level=72.0, eua_carry=0.03, coal_level=110.0, coal_winter=0.05, eurusd=1.08)
    p.update(over)
    power = forward_curve(months=months, level=p["power_level"], winter_premium=p["power_winter"])
    gas = forward_curve(months=months, level=p["gas_level"], winter_premium=p["gas_winter"],
                        slope_per_year=-0.06)
    eua = pd.Series(p["eua_level"] * (1 + p["eua_carry"]) ** (np.arange(months) / 12), index=power.index)
    coal = forward_curve(months=months, level=p["coal_level"], winter_premium=p["coal_winter"],
                         slope_per_year=-0.02)
    return pd.DataFrame({"power": power, "gas": gas, "eua": eua, "coal_usd_t": coal,
                         "coal_eur_mwh": coal / p["eurusd"] / MWH_PER_TONNE_COAL})


def clean_spark(power, gas, eua, efficiency=CCGT["efficiency"], ef_thermal=CCGT["ef_thermal"]):
    """EUR per MWh of electricity: Power - Gas/eff - EUA * EF_thermal/eff."""
    return power - gas / efficiency - eua * ef_thermal / efficiency


def clean_dark(power, coal_eur_mwh, eua, efficiency=COAL["efficiency"], ef_thermal=COAL["ef_thermal"]):
    return power - coal_eur_mwh / efficiency - eua * ef_thermal / efficiency


def spreads_table(curves: pd.DataFrame, ccgt: dict = CCGT, coal: dict = COAL) -> pd.DataFrame:
    out = curves.copy()
    out["clean_spark"] = clean_spark(curves.power, curves.gas, curves.eua, **ccgt)
    out["clean_dark"] = clean_dark(curves.power, curves.coal_eur_mwh, curves.eua, **coal)
    out["switch_eua"] = switching_price(curves, ccgt, coal)
    return out


def switching_price(curves: pd.DataFrame, ccgt: dict = CCGT, coal: dict = COAL) -> pd.Series:
    """EUA price at which gas and coal plants have the same clean margin (fuel-switch level)."""
    fuel_gap = curves.gas / ccgt["efficiency"] - curves.coal_eur_mwh / coal["efficiency"]
    ef_gap = coal["ef_thermal"] / coal["efficiency"] - ccgt["ef_thermal"] / ccgt["efficiency"]
    return fuel_gap / ef_gap


def seasonal_strips(series: pd.Series) -> pd.DataFrame:
    """Winter (Oct-Mar) and Summer (Apr-Sep) strip averages, as quoted on the gas curve."""
    idx = pd.PeriodIndex(series.index, freq="M")
    season = np.where(np.isin(idx.month, [10, 11, 12, 1, 2, 3]), "Win", "Sum")
    year = np.where(idx.month <= 3, idx.year - 1, idx.year)
    label = [f"{s}-{str(y)[2:]}" for s, y in zip(season, year)]
    return series.groupby(label, sort=False).mean().to_frame("price")


# --------------------------------------------------------------------------- #
# Winter-Summer calendar spread: simulated history and mean-reversion backtest
# --------------------------------------------------------------------------- #
def simulate_spread_history(n_days: int = 4 * DAYS, fair: float = 4.0, half_life: float = 20,
                            vol: float = 6.0, seasonal_amp: float = 1.5, seed: int = 3) -> pd.Series:
    """Win-Sum TTF spread (EUR/MWh): OU around a fair value with a yearly seasonal drift.
    vol = annualised EUR/MWh; half_life in business days."""
    rng = np.random.default_rng(seed)
    k = np.log(2) / half_life
    x = np.empty(n_days)
    x[0] = fair
    sd = vol / np.sqrt(DAYS)
    for t in range(1, n_days):
        target = fair + seasonal_amp * np.sin(2 * np.pi * t / DAYS)
        x[t] = x[t - 1] + k * (target - x[t - 1]) + sd * rng.standard_normal()
    return pd.Series(x, index=pd.bdate_range(end="2026-12-18", periods=n_days), name="win_sum")


def backtest_mean_reversion(spread: pd.Series, lookback: int = 40, entry_z: float = 1.5,
                            exit_z: float = 0.3, lots: int = 10, mwh_per_lot: float = 720.0,
                            cost_per_mwh: float = 0.05, stop_z: float = 4.0) -> tuple[pd.DataFrame, dict]:
    """Buy the spread when it is `entry_z` std below its rolling mean, sell when above; exit near
    the mean or at `stop_z`. Signal at t uses data to t-1. One TTF lot = 1 MW x 30 days = 720 MWh.
    Costs = bid-offer + fees per MWh on each leg traded (2 legs)."""
    mu, sd = spread.rolling(lookback).mean(), spread.rolling(lookback).std()
    z = ((spread - mu) / sd).shift(1)
    pos = np.zeros(len(spread))
    for i in range(1, len(spread)):
        p, zi = pos[i - 1], z.iloc[i]
        if np.isnan(zi):
            p = 0
        elif p == 0 and zi <= -entry_z:
            p = 1
        elif p == 0 and zi >= entry_z:
            p = -1
        elif p != 0 and (abs(zi) <= exit_z or abs(zi) >= stop_z):
            p = 0
        pos[i] = p
    pos = pd.Series(pos, index=spread.index)
    size = lots * mwh_per_lot
    gross = pos * spread.diff().fillna(0) * size
    costs = pos.diff().abs().fillna(0) * 2 * cost_per_mwh * size
    pnl = gross - costs
    eq = pnl.cumsum()
    # trade-level hit ratio
    trade_id = (pos.diff().fillna(0) != 0).cumsum().where(pos != 0)
    per_trade = pnl.groupby(trade_id).sum() if trade_id.notna().any() else pd.Series(dtype=float)
    stats = {
        "total_pnl": float(eq.iloc[-1]),
        "sharpe": float(pnl.mean() / pnl.std() * np.sqrt(DAYS)) if pnl.std() > 0 else 0.0,
        "max_drawdown": float((eq - eq.cummax()).min()),
        "trades": int(len(per_trade)),
        "hit_ratio": float((per_trade > 0).mean()) if len(per_trade) else 0.0,
        "costs": float(costs.sum()),
        "avg_holding_days": float(pos.ne(0).sum() / max(len(per_trade), 1)),
    }
    df = pd.DataFrame({"spread": spread, "z": z, "position": pos, "pnl": pnl, "cum_pnl": eq})
    return df, stats


def main() -> None:
    t = spreads_table(default_curves())
    print(t[["power", "gas", "eua", "clean_spark", "clean_dark", "switch_eua"]].head(12).round(2).to_string())
    print("\nSeasonal strips (TTF):")
    print(seasonal_strips(t.gas).round(2).T.to_string())
    print(f"\nCal-27 baseload clean spark {t.clean_spark.iloc[:12].mean():.2f} EUR/MWh, "
          f"clean dark {t.clean_dark.iloc[:12].mean():.2f} EUR/MWh, "
          f"fuel-switch EUA {t.switch_eua.iloc[:12].mean():.0f} EUR/t")
    _, st = backtest_mean_reversion(simulate_spread_history())
    print(f"\nWin-Sum mean reversion: P&L {st['total_pnl']:,.0f} EUR, Sharpe {st['sharpe']:.2f}, "
          f"max DD {st['max_drawdown']:,.0f}, {st['trades']} trades, hit {st['hit_ratio']:.0%}, "
          f"costs {st['costs']:,.0f}")


if __name__ == "__main__":
    main()
