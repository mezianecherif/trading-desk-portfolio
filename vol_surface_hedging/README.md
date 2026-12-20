# Vol surface & dynamic delta-hedging

**Desk relevance:** an options market maker sells volatility and hedges delta. The money is made or lost
on the gap between the vol sold and the vol realised. How often you rebalance decides how noisy that
P&L is, and how much you pay to get it.

## What it does
- **Surface:** raw-SVI total variance per expiry, `w(k) = a + b(ρ(k − m) + √((k − m)² + s²))`.
  - "Market" quotes are SVI plus bid-offer noise. SVI is refitted per expiry by least squares, then interpolated in total variance across maturities and plotted in 3D (Plotly).
- **Pricing check:** Black-Scholes at the fitted vol against the quoted price, strike by strike.
- **Greeks:** delta, gamma, vega (per vol point) and theta (per day), for calls and puts.
- **Delta-hedging Monte Carlo:**
  - the market maker sells options at σ_imp, and the stock follows GBM at σ_realised on an hourly grid;
  - hedging happens **hourly, daily or weekly** on the same paths, with transaction costs and slippage on every rebalance;
  - the P&L splits into theta earned, `½ΓS²σ_imp²dt`, and gamma paid, `−½ΓS²(dS/S)²`, plus costs and a discretisation residual.

## Results (1,000 short 1M ATM calls, 20 % vol sold, 2,000 paths)
| Rebalancing | Rebalances | Mean P&L | Std P&L | Theta earned | Gamma paid | Costs |
|---|---|---|---|---|---|---|
| Hourly | 168 | −73 | 157 | 1,162 | −1,157 | 77 |
| Daily | 21 | −26 | 413 | 1,162 | −1,153 | 37 |
| Weekly | 5 | +10 | 864 | 1,162 | −1,130 | 26 |

- When realised vol equals implied, theta and gamma cancel. Rebalancing more often **does not change the expected P&L**: it cuts the dispersion five-fold (864 → 157) and triples the costs (26 → 77).
- Sold at 20 % and realised at 25 % (daily hedge), the mean P&L is **−609**, close to vega × vol gap = −576. The hedge removes direction, not the vol bet.
- SVI fit: 0.19 vol pts RMSE. The 3M smile runs 24.8 / 20.4 / 18.3 vol at 90 % / 100 % / 110 % strikes (6.6 pts of put skew).

## Streamlit
The **Vol Surface & Delta-Hedging** page has 3D surface and smile sliders (ATM vol, skew, noise) and a greeks calculator. The simulator lets you change implied vs realised vol, maturity, strike, costs, slippage and the number of paths. It shows P&L histograms and the theta / gamma / cost decomposition for each frequency.

## Run
```bash
pip install -r requirements.txt
python vol_surface_hedging/vol.py
```

## On real data
- Fit SVI to listed quotes (Euro Stoxx 50, Brent options) and impose no-arbitrage constraints: butterfly (g(k) ≥ 0) and calendar (total variance increasing in T).
- Hedge at the smile delta, not the flat-vol delta, and model stochastic realised vol; that is where the remaining P&L variance comes from.
