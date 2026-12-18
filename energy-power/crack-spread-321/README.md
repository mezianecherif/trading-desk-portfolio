# 3-2-1 crack spread: mean-reversion backtest

**Desk relevance:** the crack spread is the refiner's margin (3 bbl crude → 2 bbl gasoline + 1 bbl distillate).
Refiners hedge it and traders trade it. It is mean-reverting, with seasonality from the summer driving season.

## What it does
- Crack ($/bbl) = (2 × RBOB × 42 + 1 × ULSD × 42 − 3 × WTI) / 3. Product prices are quoted in $/gal.
- 60-day rolling z-score, computed **on past data only**. Entry at |z| > 1.5, exit at |z| < 0.3.
- **No look-ahead:** the signal set at the close of day t is traded on day t+1.
- Costs: $0.08/bbl per round trip (4 legs).
- Reported: Sharpe, hit rate per trade, max drawdown, time in market, and sensitivity to the entry threshold.

## Results (simulated prices, 2019–2024)
| Sharpe | Trades | Hit rate | Avg P&L / trade | Max DD |
|---|---|---|---|---|
| 0.79 | 45 | 78% | $1.32/bbl | −$11.2/bbl |

The Sharpe stays between 0.6 and 0.95 across entry thresholds from 1.0 to 2.5. The result does not depend on one tuned parameter.

![backtest](output/backtest.png)

## Run
```bash
pip install -r requirements.txt
python crack_spread.py
```

## Next steps
Real NYMEX data with contract rolls, a seasonal mean instead of a flat rolling mean, and conditioning on refinery outages or inventory surprises (EIA).
