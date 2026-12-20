"""EUR yield curve: Nelson-Siegel / Svensson fit, PCA, Diebold-Li forecast and 2s10s / 2s5s10s RV.

All data are simulated (a three-factor Nelson-Siegel model with mean-reverting factors plus
pricing noise), calibrated to look like the EUR swap curve; swap in real fixings in
`simulate_history` and everything downstream is unchanged.

    python yield_curve_forecasting/curve.py
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

TENORS = np.array([0.25, 0.5, 1, 2, 3, 5, 7, 10, 15, 20, 30], dtype=float)
LABELS = ["3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "15Y", "20Y", "30Y"]
DL_TAU = 1.8          # Diebold-Li decay, in years: curvature loading peaks around 3Y
DAYS = 252


# --------------------------------------------------------------------------- #
# Nelson-Siegel / Svensson
# --------------------------------------------------------------------------- #
def ns_loadings(t: np.ndarray, tau: float) -> np.ndarray:
    x = np.asarray(t, float) / tau
    slope = (1 - np.exp(-x)) / x
    return np.column_stack([np.ones_like(x), slope, slope - np.exp(-x)])


def nelson_siegel(t, b0, b1, b2, tau):
    return ns_loadings(t, tau) @ np.array([b0, b1, b2])


def svensson(t, b0, b1, b2, b3, tau1, tau2):
    x2 = np.asarray(t, float) / tau2
    extra = (1 - np.exp(-x2)) / x2 - np.exp(-x2)
    return nelson_siegel(t, b0, b1, b2, tau1) + b3 * extra


@dataclass
class Fit:
    params: dict
    fitted: np.ndarray
    rmse_bp: float


def fit_ns(t, y) -> Fit:
    t, y = np.asarray(t, float), np.asarray(y, float)
    res = least_squares(lambda p: nelson_siegel(t, *p) - y, x0=[y[-1], y[0] - y[-1], 0.0, 2.0],
                        bounds=([-5, -15, -15, 0.05], [15, 15, 15, 30]))
    f = nelson_siegel(t, *res.x)
    return Fit(dict(zip(["beta0", "beta1", "beta2", "tau"], res.x)), f,
               float(np.sqrt(np.mean((f - y) ** 2)) * 100))


def fit_svensson(t, y) -> Fit:
    t, y = np.asarray(t, float), np.asarray(y, float)
    ns = fit_ns(t, y).params
    x0 = [ns["beta0"], ns["beta1"], ns["beta2"], 0.0, ns["tau"], 8.0]
    res = least_squares(lambda p: svensson(t, *p) - y, x0=x0,
                        bounds=([-5, -15, -15, -15, 0.05, 0.5], [15, 15, 15, 15, 30, 40]))
    f = svensson(t, *res.x)
    return Fit(dict(zip(["beta0", "beta1", "beta2", "beta3", "tau1", "tau2"], res.x)), f,
               float(np.sqrt(np.mean((f - y) ** 2)) * 100))


# --------------------------------------------------------------------------- #
# Simulated history (yields in %)
# --------------------------------------------------------------------------- #
def simulate_history(n_days: int = 3 * DAYS, seed: int = 21, noise_bp: float = 1.5) -> pd.DataFrame:
    """Daily EUR-like curves from mean-reverting Nelson-Siegel factors (level, slope, curvature)
    plus a persistent tenor-specific pricing error (AR(1), std `noise_bp`): the error mean-reverts
    over ~2 weeks, which is what relative-value trades try to capture."""
    rng = np.random.default_rng(seed)
    mean = np.array([2.9, -0.8, -0.6])            # long-run level, slope (short - long), curvature
    kappa = np.array([0.15, 0.6, 0.9]) / DAYS     # daily mean-reversion speeds
    vol = np.array([0.55, 0.65, 1.1]) / np.sqrt(DAYS)
    corr = np.array([[1, -0.4, 0.1], [-0.4, 1, 0.2], [0.1, 0.2, 1]])
    chol = np.linalg.cholesky(corr)
    beta = np.array([2.6, -0.2, -0.9])
    L = ns_loadings(TENORS, DL_TAU)
    phi = 0.93
    err = rng.normal(0, noise_bp / 100, len(TENORS))
    out = np.empty((n_days, len(TENORS)))
    for d in range(n_days):
        beta = beta + kappa * (mean - beta) + vol * (chol @ rng.standard_normal(3))
        err = phi * err + rng.normal(0, noise_bp / 100 * np.sqrt(1 - phi ** 2), len(TENORS))
        out[d] = L @ beta + err
    idx = pd.bdate_range(end=pd.Timestamp("2026-12-18"), periods=n_days)
    return pd.DataFrame(out, index=idx, columns=LABELS)


# --------------------------------------------------------------------------- #
# PCA on daily changes
# --------------------------------------------------------------------------- #
def pca(curves: pd.DataFrame, n: int = 3) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    """(loadings [tenor x PC], explained variance ratio, scores). Changes in bp.
    Signs are normalised: PC1 positive on average (level), PC2 rising with maturity (slope),
    PC3 positive in the belly (curvature)."""
    dy = curves.diff().dropna() * 100
    x = dy - dy.mean()
    cov = np.cov(x.values, rowvar=False)
    val, vec = np.linalg.eigh(cov)
    order = np.argsort(val)[::-1]
    val, vec = val[order], vec[:, order]
    if vec[:, 0].mean() < 0:
        vec[:, 0] *= -1
    if vec[-1, 1] - vec[0, 1] < 0:
        vec[:, 1] *= -1
    belly = curves.columns.get_loc("5Y")
    if vec[belly, 2] < 0:
        vec[:, 2] *= -1
    names = ["PC1 level", "PC2 slope", "PC3 curvature"][:n] + [f"PC{i + 1}" for i in range(3, n)]
    load = pd.DataFrame(vec[:, :n], index=curves.columns, columns=names)
    explained = pd.Series(val[:n] / val.sum(), index=names)
    scores = pd.DataFrame(x.values @ vec[:, :n], index=dy.index, columns=names)
    return load, explained, scores


# --------------------------------------------------------------------------- #
# Diebold-Li forecast: fixed-tau NS betas by OLS each day, AR(1) on each beta
# --------------------------------------------------------------------------- #
def dl_betas(curves: pd.DataFrame, tau: float = DL_TAU) -> pd.DataFrame:
    L = ns_loadings(TENORS, tau)
    b, *_ = np.linalg.lstsq(L, curves.values.T, rcond=None)
    return pd.DataFrame(b.T, index=curves.index, columns=["level", "slope", "curvature"])


def dl_forecast(curves: pd.DataFrame, horizon: int = 21, tau: float = DL_TAU) -> pd.Series:
    """Curve forecast `horizon` business days ahead (AR(1) on horizon-spaced betas)."""
    betas = dl_betas(curves, tau)
    fc = []
    for col in betas:
        y = betas[col].values
        a, c = np.polyfit(y[:-horizon], y[horizon:], 1)   # b_{t+h} = c + a b_t
        fc.append(c + a * y[-1])
    return pd.Series(ns_loadings(TENORS, tau) @ np.array(fc), index=curves.columns)


def dl_backtest(curves: pd.DataFrame, horizon: int = 21, start: int = 2 * DAYS, step: int = 5) -> dict:
    """Out-of-sample RMSE (bp) of Diebold-Li vs random walk, refitted every `step` days."""
    err_dl, err_rw = [], []
    for i in range(start, len(curves) - horizon, step):
        hist = curves.iloc[: i + 1]
        actual = curves.iloc[i + horizon].values
        err_dl.append(dl_forecast(hist, horizon).values - actual)
        err_rw.append(hist.iloc[-1].values - actual)
    rmse = lambda e: pd.Series(np.sqrt(np.mean(np.square(e), axis=0)) * 100, index=curves.columns)  # noqa: E731
    return {"diebold_li": rmse(err_dl), "random_walk": rmse(err_rw), "n": len(err_dl)}


# --------------------------------------------------------------------------- #
# Carry & roll-down, relative-value backtests
# --------------------------------------------------------------------------- #
def mod_duration(y_pct: float, T: float) -> float:
    """Modified duration of a par bond (annual coupon = yield)."""
    y = y_pct / 100
    if T < 1 or abs(y) < 1e-9:
        return T / (1 + y) if T < 1 else T
    return (1 - (1 + y) ** -T) / y


def carry_roll_bp(curve: pd.Series, tenor: str, horizon_m: int = 3, funding: str = "3M") -> dict:
    """Carry and roll-down of a long position, in bp of yield over `horizon_m` months."""
    T = TENORS[LABELS.index(tenor)]
    h = horizon_m / 12
    y = curve[tenor]
    y_rolled = float(np.interp(T - h, TENORS, curve.values))
    D = mod_duration(y, T)
    carry = (y - curve[funding]) * h / D * 100
    roll = (y - y_rolled) * 100
    return {"tenor": tenor, "yield_%": y, "carry_bp": carry, "roll_bp": roll, "total_bp": carry + roll}


def rv_series(curves: pd.DataFrame, trade: str) -> pd.Series:
    """Spread in bp. steepener: 10Y - 2Y. butterfly: 2*5Y - 2Y - 10Y (belly cheapness)."""
    if trade == "steepener":
        return (curves["10Y"] - curves["2Y"]) * 100
    return (2 * curves["5Y"] - curves["2Y"] - curves["10Y"]) * 100


def rv_carry_bp_per_day(curves: pd.DataFrame, trade: str, horizon_m: int = 3) -> pd.Series:
    """Daily carry+roll of the DV01-neutral package (position +1), bp of spread per day.
    steepener +1 = long 2Y / short 10Y; butterfly +1 = short belly 5Y / long wings 50-50
    (both gain when the spread in `rv_series` rises)."""
    out = []
    for _, c in curves.iterrows():
        cr = {t: carry_roll_bp(c, t, horizon_m)["total_bp"] for t in ("2Y", "5Y", "10Y")}
        out.append(cr["2Y"] - cr["10Y"] if trade == "steepener"
                   else 0.5 * (cr["2Y"] + cr["10Y"]) - cr["5Y"])
    return pd.Series(out, index=curves.index) / (horizon_m * 21)


def backtest_rv(curves: pd.DataFrame, trade: str = "steepener", dv01: float = 10_000.0,
                lookback: int = 60, entry_z: float = 1.0, exit_z: float = 0.25,
                cost_bp: float = 0.25, horizon_m: int = 3) -> tuple[pd.DataFrame, dict]:
    """Mean-reversion on the spread z-score, DV01-neutral, with carry & roll and costs.

    position +1 = long the spread (steepener, or short belly vs wings for the fly); P&L per day =
    pos * dv01 * d spread + pos * dv01 * carry_roll_per_day - |d pos| * dv01 * cost_bp.
    The signal uses data up to t-1 only (no look-ahead)."""
    s = rv_series(curves, trade)
    mu, sd = s.rolling(lookback).mean(), s.rolling(lookback).std()
    z = ((s - mu) / sd).shift(1)
    pos = np.zeros(len(s))
    for i in range(1, len(s)):
        p = pos[i - 1]
        zi = z.iloc[i]
        if np.isnan(zi):
            p = 0
        elif p == 0 and zi <= -entry_z:
            p = 1            # spread unusually low -> buy it
        elif p == 0 and zi >= entry_z:
            p = -1
        elif p != 0 and abs(zi) <= exit_z:
            p = 0
        pos[i] = p
    pos = pd.Series(pos, index=s.index)
    move = s.diff().fillna(0)
    cr = rv_carry_bp_per_day(curves, trade, horizon_m)
    pnl_move = pos * dv01 * move
    pnl_carry = pos * dv01 * cr
    costs = pos.diff().abs().fillna(0) * dv01 * cost_bp
    pnl = pnl_move + pnl_carry - costs
    df = pd.DataFrame({"spread_bp": s, "z": z, "position": pos, "pnl_move": pnl_move,
                       "pnl_carry_roll": pnl_carry, "costs": costs, "pnl": pnl,
                       "cum_pnl": pnl.cumsum()})
    daily = pnl[pos.ne(0) | pos.shift().fillna(0).ne(0)]
    eq = df["cum_pnl"]
    stats = {
        "total_pnl": float(eq.iloc[-1]),
        "sharpe": float(pnl.mean() / pnl.std() * np.sqrt(DAYS)) if pnl.std() > 0 else 0.0,
        "max_drawdown": float((eq - eq.cummax()).min()),
        "trades": int((pos.diff().fillna(0) != 0).sum()),
        "days_in_market": int(pos.ne(0).sum()),
        "hit_ratio_days": float((daily > 0).mean()) if len(daily) else 0.0,
        "carry_roll_share": float(pnl_carry.sum() / pnl.sum()) if pnl.sum() else 0.0,
    }
    return df, stats


def main() -> None:
    curves = simulate_history()
    today = curves.iloc[-1]
    ns, sv = fit_ns(TENORS, today.values), fit_svensson(TENORS, today.values)
    print(f"Today's curve: 2Y {today['2Y']:.2f}%  10Y {today['10Y']:.2f}%  30Y {today['30Y']:.2f}%")
    print(f"Nelson-Siegel RMSE {ns.rmse_bp:.2f} bp | Svensson RMSE {sv.rmse_bp:.2f} bp")
    _, ev, _ = pca(curves)
    print("PCA explained variance:", ", ".join(f"{k} {v:.1%}" for k, v in ev.items()),
          f"(top 3: {ev.sum():.1%})")
    bt = dl_backtest(curves)
    print(f"Diebold-Li 1M forecast RMSE (avg over tenors, {bt['n']} OOS dates): "
          f"{bt['diebold_li'].mean():.1f} bp vs random walk {bt['random_walk'].mean():.1f} bp")
    print(pd.DataFrame([carry_roll_bp(today, t) for t in ("2Y", "5Y", "10Y", "30Y")]).round(2)
          .to_string(index=False))
    for trade in ("steepener", "butterfly"):
        _, st = backtest_rv(curves, trade)
        print(f"{trade:<10} P&L {st['total_pnl']:>10,.0f} EUR  Sharpe {st['sharpe']:.2f}  "
              f"MaxDD {st['max_drawdown']:,.0f}  trades {st['trades']}  "
              f"hit {st['hit_ratio_days']:.0%}")


if __name__ == "__main__":
    main()
