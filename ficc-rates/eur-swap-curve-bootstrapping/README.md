# EUR swap curve bootstrapping (OIS / EURIBOR dual-curve)

**Desk relevance:** every rates desk (EUR swaps, EGB RV, XVA) rebuilds the curve each morning. Getting the
discounting right (€STR) and separating it from projection (EURIBOR 6M) is the base for pricing and risk.

## What it does
1. **€STR OIS discount curve.** Money-market points (≤ 1Y) are solved directly. Annual OIS par swaps 2Y–30Y are bootstrapped sequentially: `DF_n = (1 − S_n·ΣDF_i) / (1 + S_n)`.
2. **EURIBOR 6M projection curve.** IRS par rates (annual 30/360 fixed vs semi-annual floating) are bootstrapped with Brent's root finder. Every cash flow is discounted on the OIS curve (post-2008 dual-curve framework).
3. **Interpolation.** Cubic spline on zero rates, with log-linear discount factors inside the bootstrap.
4. **No-arbitrage checks.** Discount factors are strictly decreasing, 6M forwards are positive, forward smoothness is reported, and every input swap is repriced.

## Results (illustrative late-2025 quotes)
| Check | Result |
|---|---|
| Max IRS repricing error | **0.00 bp** (12 swaps 1Y–30Y) |
| Discount factors monotonic | ✅ |
| 6M forwards positive | ✅ |
| 6M–OIS basis | ~20 bp at 1Y, declining to ~11 bp at 30Y |

![curves](output/curves.png)

## Run
```bash
pip install -r requirements.txt
python bootstrap.py
```

## Next steps
- Real schedules: T+2 spot, modified following, ACT/360 on the floating leg, and the official fixing calendar.
- Global fit (Nelson-Siegel-Svensson or a monotone-convex spline) to compare with the sequential bootstrap.
- Bucketed DV01 by bumping each par quote, then hedging with liquid swaps.
