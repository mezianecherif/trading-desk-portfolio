# EUR yield curve: Nelson-Siegel, PCA, forecasting & relative value

**Desk relevance:** a rates trader has three questions every morning. What does the curve look like
once the noise is removed? Which factor am I exposed to? Which curve trade pays me to wait? This module
answers each one on a 3M–30Y EUR curve.

## What it does
- **Curve fit:** Nelson-Siegel and Svensson fitted by non-linear least squares on 11 tenors. Reports β (level, slope, curvature), τ and the fit RMSE in bp.
- **PCA** on daily changes (bp):
  - loadings and explained variance for PC1 (level), PC2 (slope) and PC3 (curvature);
  - signs are normalised so the factors read the same way every time.
- **Forecast:** Diebold-Li, i.e. fixed-τ Nelson-Siegel betas estimated by OLS each day, plus an AR(1) on each beta at the forecast horizon.
  - Evaluated **out of sample** against a random walk.
- **Carry & roll-down** per tenor over 3 months, funded at 3M. Carry = (y − r)·h / D; roll = y(T) − y(T − h).
- **Relative value:** DV01-neutral 2s10s steepener and 2s5s10s butterfly, traded on a rolling z-score.
  - The signal uses data to t−1 only.
  - The P&L is split into curve move + carry & roll − costs.
  - Reports Sharpe, max drawdown, number of trades and hit ratio.

## Results (simulated, 3 years of daily curves)
| Check | Result |
|---|---|
| Nelson-Siegel / Svensson fit | 0.91 bp / 0.83 bp RMSE |
| PCA | Level 87.1 %, slope 10.0 %, curvature 1.5 % (98.6 % in total) |
| Diebold-Li 1M forecast vs random walk | 21.9 bp vs 20.3 bp RMSE (47 out-of-sample dates) |
| 2s5s10s fly, mean reversion, €10k DV01 | +€259k, Sharpe 0.41, max DD −€222k, 39 trades |
| 2s10s steepener, mean reversion | +€9k, Sharpe 0.01: **no edge** |

What these results show:
- **Diebold-Li does not beat the random walk at one month.** This is the usual finding on real data too. Factor models earn their keep in risk decomposition and scenario design more than in calling direction.
- **The fly works but the steepener does not.** In the simulation, tenor-specific pricing errors mean-revert over about two weeks, which is what a fly trades. The slope follows a slow, trending factor, so mean reversion on 2s10s finds nothing.

## Streamlit
The **Yield Curve & RV** page lets you pick any date, refit, see the PCA, change the forecast horizon, and tune the RV backtest (lookback, entry z-score, DV01, costs).

## Run
```bash
pip install -r requirements.txt
python yield_curve_forecasting/curve.py
```

## On real data
- Swap `simulate_history` for daily €STR / EURIBOR swap or Bund yields; everything downstream is unchanged.
- Expect a larger PC1 share in calm periods and fat tails around ECB meetings.
- The RV signal should then be conditioned on carry (only take trades that pay to wait) and on the supply calendar.
