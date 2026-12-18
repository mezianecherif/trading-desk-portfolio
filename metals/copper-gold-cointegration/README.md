# Copper / gold cointegration stat-arb

**Desk relevance:** the copper/gold ratio is a classic growth-vs-safety gauge watched by metals and macro desks.
A cointegrated pair can be traded as a relative-value spread with a defined hedge ratio.

## What it does
1. **Engle-Granger.** OLS of log copper on log gold over a formation window gives the hedge ratio β. An ADF test is run on the residual spread.
2. **Speed of mean reversion.** AR(1) on the spread, with half-life = −ln 2 / ln φ. This sets the holding period and the z-score window.
3. **Out-of-sample trading.** Formation mean and std, no look-ahead. Entry at |z| > 1.75, exit at |z| < 0.25, stop-loss at |z| > 4. 5 bp cost per leg.

## Results (simulated prices)
| β | ADF p-value | Half-life | OOS trades | OOS return | Sharpe | Max DD |
|---|---|---|---|---|---|---|
| 1.31 | 0.003 | 15 days | 6 | +17.6% | 2.0 | −2.5% |

> With few trades, the Sharpe is noisy. On real data, cointegration between copper and gold is unstable, so the
> next step is a rolling re-estimation and a Kalman-filter hedge ratio.

![spread](output/spread_backtest.png)

## Run
```bash
pip install -r requirements.txt
python cointegration.py
```
