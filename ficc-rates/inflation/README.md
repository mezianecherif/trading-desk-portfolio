# EUR inflation breakevens: linkers vs inflation swaps

**Desk relevance:** an inflation desk quotes the same expectation in two markets: government linkers
(OATei, BTP€i, DBRei) and HICPxT swaps. Knowing how each breakeven is built, and why the two differ,
is the starting point for relative-value trades (linker vs swap) and for hedging CPI prints.

> **Data disclaimer.** Nominal rates, real rates and swap quotes are **illustrative or simulated**, not market
> data. **Only the HICPxT history is real**: Eurostat dataset `prc_hicp_midx`, euro area (`EA`), overall index
> excluding tobacco (`TOT_X_TBC`), 2015 = 100.

## Approach A: breakeven from linkers
- **Nominal curve:** €STR OIS discount factors from the [swap curve bootstrapping](../eur-swap-curve-bootstrapping)
  project, converted to annual zero rates: `z(T) = DF(T)^(-1/T) − 1`.
- **Real curve:** illustrative real zero rates by maturity (editable in the app), linear interpolation.
- **Breakeven (exact Fisher):** `(1 + n) = (1 + r)(1 + π)`, so **`π(T) = (1 + n(T)) / (1 + r(T)) − 1`**.

## Approach B: inflation swaps
1. **Seasonality.** Monthly log changes `x(y, m) = ln I(y, m) − ln I(y, m−1)`. For each complete year, remove that
   year's average: `d(y, m) = x(y, m) − mean_m x(y, ·)`. Then `s_m = mean_y d(y, m)` over the last N years
   (10 by default). Each year's deviations sum to zero, so **`Σ s_m = 0`**: seasonality moves the index inside
   the year but not from one year to the next.
2. **Zero-coupon inflation curve.** Quotes `ZC(T)` at pillars, with `I(base + 12T) = I_base · (1 + ZC(T))^T`.
3. **Forward index curve (monthly).** `I(k) = I_base · exp(G(k) + S(k))`, k months after the base month:
   - `G(k)`: trend, linear in k between pillars, `G(12T) = T · ln(1 + ZC(T))`;
   - `S(k) = Σ_{j=1..k} s_{month(base+j)}`: cumulated seasonality, zero after each whole year, so the pillars
     reprice exactly.
4. **Indexation lag.** 3 months: the base month is the last published HICPxT, and a swap traded 3 months later
   references `I(base)` at the start and `I(base + 12T)` at maturity.
5. **Zero-coupon swap** (one exchange at T, value to the inflation receiver):
   `V = N · DF(T) · [I(base+12T)/I_base − (1 + K)^T]`, fair rate `K* = (I(base+12T)/I_base)^(1/T) − 1`.
   For whole-year maturities `K* = ZC(T)`; for broken dates (2.5Y…) the seasonality shows up in `K*`.
6. **Year-on-year swap** (annual exchanges):
   `V = N · Σ_i DF(t_i) · (YoY_i − K)`, with `YoY_i = I(12i)/I(12(i−1)) − 1`, and fair rate
   `K* = Σ DF_i·YoY_i / Σ DF_i`.

## A vs B: what the gap means
The app shows `breakeven_B − breakeven_A` by maturity. In the market, swap breakevens usually sit **above** linker
breakevens. The gap mixes:
- the liquidity and repo/funding premium of linkers (harder to finance and less liquid than nominal bonds);
- structural demand from inflation payers in swaps (pension funds and insurers hedging liabilities);
- the asset-swap spread: here the nominal leg is a swap (€STR) curve while real yields come from bonds;
- conventions: lag interpolation of linkers (daily interpolated reference index) vs the flat 3-month lag of
  swaps, seasonality and fixing month.

With illustrative inputs the **size** of the gap says nothing; the module only shows the **method**.

## CPI print scenario
A surprise of `s` bp on the monthly print raises the published index by `s` bp. With a share `p` passed to the
whole forward curve (1 = permanent level shift), a seasoned ZC swap (base index already fixed) moves by
**`dV = N · DF(T) · I(T)/I_base · p · s / 10,000`**: about €9,900 for +10 bp on €10m 5Y.

## Run
```bash
pip install -r requirements-dev.txt
streamlit run app.py          # page "EUR Inflation Breakevens"
pytest ficc-rates/inflation   # unit tests
```
The page downloads HICPxT from the Eurostat API and falls back to `data/hicp_ea_xt_demo.csv` (a real Eurostat
snapshot, 2000-12 → 2025-12) when the network is unavailable.

## Tests
Discount factors strictly decreasing · breakeven = 0 when nominal = real · seasonality sums to zero over the year
and vanishes after whole years · swap pillars repriced exactly · ZC and YoY swaps worth zero at their fair rate ·
CPI surprise P&L linear.

## Limits
- Illustrative market inputs; no day counts, calendars or settlement lags.
- Linker breakeven ignores the real-coupon structure (zero rates are given, not bootstrapped from OATei / BTP€i
  prices) and the deflation floor at par on linker redemptions.
- YoY swap without **convexity adjustment** (fair rate slightly misstated, more so for long maturities).
- Seasonality is constant and additive; it does not handle the 2020–2023 energy shock separately or the drift
  of sales seasons, and there is no fixings-based front end (the first months come only from seasonality + trend).
- `prc_hicp_midx` stops at 2025-12 (last update February 2026). Eurostat seems to have moved HICP to a new
  dataset after the COICOP 2018 classification change: check the successor dataset and its codes.

## Questions for an inflation trader
1. **Which nominal curve for the linker breakeven?** I divide by €STR OIS zero rates, which mixes a swap curve with
   bond real yields. Would you rather compare like for like (Bund/OAT nominal vs OATei / DBRei), or compare linker
   and swap breakevens on an asset-swap basis, and how do you treat the asset-swap spread?
2. **How do you estimate seasonality?** I average 10 years of de-trended monthly log changes, 2021–2023 included.
   Do desks exclude the energy-shock years, weight recent years more, or calibrate seasonality to traded fixings
   (monthly HICPxT fixings swaps) rather than to history?
3. **How much of a CPI surprise passes to the curve?** My scenario assumes a share of the surprise persists in every
   future fixing (a level shift). In practice, does a surprise mostly move the front fixings and 1–2Y swaps, and how
   do you think about it on a seasoned swap where the base index is fixed?
