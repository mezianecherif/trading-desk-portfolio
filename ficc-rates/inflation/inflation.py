"""
Euro-area inflation breakevens: linkers (approach A) vs inflation swaps (approach B).

A. Bonds:  breakeven(T) = (1 + nominal_zero(T)) / (1 + real_zero(T)) - 1          (Fisher, exact)
B. Swaps:  HICPxT seasonality from Eurostat, zero-coupon inflation curve, forward index curve
           with a 3-month indexation lag, pricing of zero-coupon and year-on-year swaps.

Only the HICP history is real (Eurostat prc_hicp_midx, euro area, overall index excluding tobacco).
Every market rate (nominal, real, swap quotes) is illustrative.
Conventions: annual compounding for zero rates, months counted from the base (reference) month,
one year = 12 months, no day counts or business-day calendars.
"""
from __future__ import annotations

import importlib.util
import json
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DEMO_CSV = HERE / "data" / "hicp_ea_xt_demo.csv"
BOOTSTRAP = HERE.parent / "eur-swap-curve-bootstrapping" / "bootstrap.py"
EUROSTAT_URL = ("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_hicp_midx"
                "?format=JSON&lang=EN&geo=EA&unit=I15&coicop=TOT_X_TBC")

# Illustrative quotes (%, annual compounding). Shape only: not market data.
REAL_ZERO_DEFAULT = {1: 0.10, 2: 0.15, 3: 0.22, 5: 0.35, 7: 0.40, 10: 0.55, 15: 0.55, 20: 0.50, 30: 0.40}
ZCIS_DEFAULT = {1: 1.95, 2: 1.92, 3: 1.93, 5: 1.98, 7: 2.03, 10: 2.10, 15: 2.20, 20: 2.26, 30: 2.30}


# --------------------------------------------------------------------------- nominal curve
def _load_bootstrap():
    """Import ficc-rates/eur-swap-curve-bootstrapping/bootstrap.py (folder name has a hyphen)."""
    spec = importlib.util.spec_from_file_location("eur_bootstrap", BOOTSTRAP)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def nominal_discount_factors(maturities: np.ndarray) -> np.ndarray:
    """€STR OIS discount factors DF(T), reusing the dual-curve bootstrap (log-linear interpolation)."""
    bs = _load_bootstrap()
    ois = bs.bootstrap_ois()
    return np.array([bs.log_linear(ois, float(t)) for t in maturities])


def zero_from_df(df: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Annually compounded zero rate: DF = (1 + z)^-T  =>  z = DF^(-1/T) - 1."""
    return np.asarray(df) ** (-1.0 / np.asarray(t, float)) - 1


def interp_zero(quotes: dict[float, float], t: np.ndarray) -> np.ndarray:
    """Linear interpolation of zero rates (decimal) between pillars, flat outside."""
    pillars = np.array(sorted(quotes), float)
    rates = np.array([quotes[p] for p in sorted(quotes)]) / 100
    return np.interp(np.asarray(t, float), pillars, rates)


# --------------------------------------------------------------------------- approach A
def breakeven_from_bonds(nominal_zero: np.ndarray, real_zero: np.ndarray) -> np.ndarray:
    """Exact Fisher breakeven: (1 + n) = (1 + r)(1 + pi)  =>  pi = (1 + n)/(1 + r) - 1."""
    return (1 + np.asarray(nominal_zero)) / (1 + np.asarray(real_zero)) - 1


# --------------------------------------------------------------------------- HICP data
def parse_eurostat_json(payload: dict) -> pd.Series:
    """Turn a Eurostat JSON-stat answer (one geo/unit/coicop) into a monthly Series."""
    time_index = payload["dimension"]["time"]["category"]["index"]      # {"1996-01": 0, ...}
    by_pos = {pos: period for period, pos in time_index.items()}
    values = {by_pos[int(k)]: float(v) for k, v in payload["value"].items()}
    s = pd.Series(values, name="hicp_xt").sort_index()
    s.index = pd.PeriodIndex(s.index, freq="M")
    return s


def fetch_hicp(timeout: float = 10.0) -> tuple[pd.Series, str]:
    """HICPxT euro area from the Eurostat API, or the demo CSV if the network is unavailable."""
    try:
        with urllib.request.urlopen(EUROSTAT_URL, timeout=timeout) as resp:
            return parse_eurostat_json(json.load(resp)), "Eurostat API (live)"
    except Exception:                                   # offline, proxy, API change...
        return load_demo_hicp(), f"demo CSV ({DEMO_CSV.name}, Eurostat snapshot)"


def load_demo_hicp() -> pd.Series:
    """Offline fallback: snapshot of the same Eurostat series saved in data/."""
    df = pd.read_csv(DEMO_CSV)
    s = pd.Series(df["hicp_xt"].to_numpy(), index=pd.PeriodIndex(df["month"], freq="M"), name="hicp_xt")
    return s.sort_index()


# --------------------------------------------------------------------------- seasonality
def monthly_seasonality(hicp: pd.Series, years: int = 10) -> pd.Series:
    """Additive seasonal factors s_1..s_12 of monthly log changes, summing to zero over the year.

    For each complete calendar year y: d(y, m) = dlog I(y, m) - mean_m dlog I(y, .)
    (removes that year's trend, i.e. its average inflation). Then s_m = mean_y d(y, m).
    Each year's deviations sum to zero, so the average does too.
    """
    dlog = np.log(hicp).diff().dropna()
    frame = pd.DataFrame({"year": dlog.index.year, "month": dlog.index.month, "x": dlog.to_numpy()})
    complete = frame.groupby("year")["month"].transform("count") == 12
    frame = frame[complete]
    last_years = sorted(frame["year"].unique())[-years:]
    frame = frame[frame["year"].isin(last_years)].copy()
    frame["dev"] = frame["x"] - frame.groupby("year")["x"].transform("mean")
    s = frame.groupby("month")["dev"].mean().reindex(range(1, 13), fill_value=0.0)
    return s - s.mean()                                   # removes rounding residue


# --------------------------------------------------------------------------- approach B
@dataclass
class InflationCurve:
    """Zero-coupon inflation curve and forward HICPxT index, monthly, from the base month.

    base_month: reference month of today's swaps (= trade month - lag); its index is known.
    zc: zero-coupon swap quotes {maturity years: % rate}. Pillar T reprices exactly:
        I(base + 12T) = I_base * (1 + ZC(T))^T.
    seasonality: s_1..s_12 (log, sum zero). Between pillars, the log index is linear in
        months plus the cumulated seasonal deviations, which are zero again after 12 months.
    """
    base_month: pd.Period
    base_index: float
    zc: dict[float, float]
    seasonality: pd.Series
    lag_months: int = 3

    def log_growth(self, k: np.ndarray) -> np.ndarray:
        """Trend part: G(k) = (k/12) ln(1 + ZC(k/12)), linear in k between pillars, G(0) = 0."""
        pillars = np.array(sorted(self.zc), float)
        g_pillars = pillars * np.log1p(np.array([self.zc[p] for p in sorted(self.zc)]) / 100)
        k_p = np.concatenate([[0.0], 12 * pillars])
        g_p = np.concatenate([[0.0], g_pillars])
        k = np.asarray(k, float)
        # beyond the last pillar: extend with the last zero rate
        last_rate = np.log1p(self.zc[max(self.zc)] / 100) / 12
        return np.where(k <= k_p[-1], np.interp(k, k_p, g_p), g_p[-1] + (k - k_p[-1]) * last_rate)

    def seasonal_offset(self, k: np.ndarray) -> np.ndarray:
        """S(k) = sum of s_m over the k months after the base month (S(12n) = 0)."""
        k = np.atleast_1d(np.asarray(k, int))
        months = [(self.base_month + j).month for j in range(1, int(k.max()) + 1)] if k.max() > 0 else []
        cum = np.concatenate([[0.0], np.cumsum([self.seasonality[m] for m in months])])
        return cum[k]

    def index(self, k: np.ndarray) -> np.ndarray:
        """Forward HICPxT for reference month base + k: I_base * exp(G(k) + S(k))."""
        return self.base_index * np.exp(self.log_growth(k) + self.seasonal_offset(k))

    def forward_table(self, years: int = 10) -> pd.DataFrame:
        """Monthly forward index with and without seasonality, by reference and payment month."""
        k = np.arange(0, 12 * years + 1)
        ref = [self.base_month + int(i) for i in k]
        return pd.DataFrame({
            "reference_month": [str(p) for p in ref],
            "payment_month": [str(p + self.lag_months) for p in ref],
            "index_flat": self.base_index * np.exp(self.log_growth(k)),
            "index_seasonal": self.index(k),
        })


def zc_fair_rate(curve: InflationCurve, maturity_years: float) -> float:
    """Equilibrium ZC rate: (1 + K)^T = I(ref_T) / I_base  =>  K = (I(ref_T)/I_base)^(1/T) - 1."""
    k = round(12 * maturity_years)
    return float((curve.index(k)[0] / curve.base_index) ** (1 / maturity_years) - 1)


def zc_swap_value(curve: InflationCurve, df_pay: float, maturity_years: float, fixed_rate: float,
                  notional: float) -> float:
    """Value to the inflation receiver (pays fixed), one exchange at T:
    V = N * DF(T) * [ I(ref_T)/I_base - (1 + K)^T ]."""
    k = round(12 * maturity_years)
    ratio = curve.index(k)[0] / curve.base_index
    return float(notional * df_pay * (ratio - (1 + fixed_rate) ** maturity_years))


def yoy_forwards(curve: InflationCurve, years: int) -> np.ndarray:
    """Forward year-on-year rates I(12i)/I(12(i-1)) - 1, i = 1..years (no convexity adjustment)."""
    idx = curve.index(np.arange(0, 12 * years + 1, 12))
    return idx[1:] / idx[:-1] - 1


def yoy_fair_rate(curve: InflationCurve, dfs: np.ndarray) -> float:
    """Equilibrium YoY rate: sum_i DF_i (yoy_i - K) = 0  =>  K = sum DF_i yoy_i / sum DF_i."""
    yoy = yoy_forwards(curve, len(dfs))
    return float(np.sum(dfs * yoy) / np.sum(dfs))


def yoy_swap_value(curve: InflationCurve, dfs: np.ndarray, fixed_rate: float, notional: float) -> float:
    """Value to the inflation receiver: V = N * sum_i DF_i (yoy_i - K)."""
    yoy = yoy_forwards(curve, len(dfs))
    return float(notional * np.sum(dfs * (yoy - fixed_rate)))


# --------------------------------------------------------------------------- CPI scenario
def cpi_surprise_pnl(curve: InflationCurve, df_pay: float, maturity_years: float, notional: float,
                     surprise_bp: float, persistence: float = 1.0) -> float:
    """P&L of a seasoned ZC swap (inflation receiver, base index already fixed) after a print
    surprise. A surprise of s bp lifts the published index by s bp; with persistence p the
    whole forward index curve moves by p * s bp (p = 1: a level shift that never reverses).
    dV = N * DF(T) * I(ref_T)/I_base * p * s / 10,000.
    """
    k = round(12 * maturity_years)
    ratio = curve.index(k)[0] / curve.base_index
    return float(notional * df_pay * ratio * persistence * surprise_bp / 1e4)
