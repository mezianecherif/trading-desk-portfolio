# Brent implied-volatility surface & Black-76 pricing

**Desk relevance:** oil options trade on futures, so they are priced with Black-76. The surface shows a
persistent **put skew** (crash risk) and a downward-sloping term structure. Quoting off-grid strikes and
expiries requires a clean interpolation scheme.

## What it does
1. Generates a synthetic ICE Brent chain: 6 expiries × 9 strikes, OTM options only, on a backwardated futures strip, with bid/ask noise.
2. Backs out implied vols from mid prices with Black-76 and a Brent-Dekker root finder.
3. Builds the surface in (log-moneyness, √T) and interpolates bilinearly (√T makes the term structure closer to linear).
4. Prices an off-grid put, with delta, gamma, vega (per vol point) and 1-day theta.

## Results
- Off-grid 70 put, 0.4Y (F = 73.12): IV **27.7%**, price **$3.54**, Δ −0.36, vega $0.17 per vol point, θ −$0.016/day.
- The 90/110 risk reversal falls from **3.6 vol points at 1M to 1.6 at 1Y**, the typical shape of an oil skew.

![surface](output/vol_surface.png)

## Run
```bash
pip install -r requirements.txt
python vol_surface.py
```

## Next steps
SVI or SABR fit per expiry with no-arbitrage constraints (butterfly / calendar), sticky-strike vs sticky-delta P&L, and real ICE settlement data.
