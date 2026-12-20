# Power & gas spread engine: clean spark / dark spreads, seasonality, Winter–Summer backtest

**Desk relevance:** a gas-fired plant is a call option on the clean spark spread. A utility's trading desk
hedges that margin month by month, and the TTF Winter–Summer spread is the curve's main seasonal trade:
storage economics in one number.

## What it does
- **Forward curves** over 12–24 months, all parametric so every input is a slider:
  - power (€/MWh), TTF gas (€/MWh) and API2 coal ($/t, converted to €/MWh thermal), each with a winter premium and a slope;
  - EUA carbon (€/t) with carry.
- **Clean spark** (CCGT): `P − G/η − EUA × 0.202/η`. **Clean dark** (coal): `P − C/η − EUA × 0.341/η`. Both in € per MWh of electricity.
- **Fuel-switch price:** the EUA level at which gas and coal plants earn the same clean margin, which tells you who sits first in the merit order.
- **Seasonal strips:** Winter (Oct–Mar) and Summer (Apr–Sep) averages, quoted the way the gas curve trades.
- **Winter–Summer backtest:**
  - the spread follows a mean-reverting process around a seasonal fair value;
  - the strategy enters on a rolling z-score (signal at t−1) and exits near the mean or at a stop;
  - lots are 720 MWh, and costs are charged per leg traded;
  - reported: Sharpe, max drawdown, hit ratio per trade and costs paid.

## Results (default curves, Cal-27)
| Metric | Value |
|---|---|
| Baseload clean spark (CCGT 55 %) | −0.13 €/MWh on average; positive in winter (+9.8 in Jan), negative in summer (−10.2 in Jul) |
| Clean dark (coal 38 %) | −16.7 €/MWh: coal is out of the money at €72 EUA |
| Fuel-switch EUA | €42/t, well below the €72 EUA, so gas runs ahead of coal |
| Win–Sum mean reversion (10 lots, entry z 1.5) | +€48k, Sharpe 0.38, 32 trades, 75 % hit, of which €45k paid in costs |

Sensitivity to the entry threshold:

| Entry \|z\| | 1.0 | 1.5 | 2.0 | 2.5 |
|---|---|---|---|---|
| Sharpe | 0.50 | 0.38 | 0.71 | 1.24 |
| Trades | 48 | 32 | 23 | 13 |

Costs eat almost half of the gross P&L at entry z = 1.5. Fewer, larger dislocations work better, but with only 13 trades the 2.5 result is not statistically solid.
The spread is mean-reverting **by construction** here. The useful output is how much of the edge survives costs and parameter choice, not whether the real spread mean-reverts.

## Streamlit
The **Power & Gas Spreads** page lets you change the curves, plant efficiencies and EUA; the spreads, fuel switch and merit order update live. You can also re-run the backtest with your own half-life, vol, lookback and costs.

## Run
```bash
pip install -r requirements.txt
python commodities_spread_engine/spreads.py
```

## On real data
- Use EEX settlement prices for power, ICE Endex for TTF, ICE for EUA and API2.
- Add peak / off-peak shapes, plant outages and start-up costs (a spark spread option is not a strip of forwards).
- For Winter–Summer, add storage-injection economics and fill levels (AGSI+) as a conditioning signal.
