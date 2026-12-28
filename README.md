# Trading desk portfolio – Méziane Cherif

ESCP **Master in Finance** · ex-intern on the **EGB desk at Aurel BGC** · Associate & co-founder of the Commodities programme at **Insider Coaching** ·
former **Pôle France Espoir** fencer. Looking for a **Markets / Trading / Commodities internship: 6-month off-cycle from January 2027, or Summer 2027**.

**▶ [Live desk tools (Streamlit)](https://trading-desk-portfolio-jig5dnftrg2psoct2nutyt.streamlit.app/)** · [LinkedIn](https://www.linkedin.com/in/mezianecherif)

Every project is self-contained (code, simulated or public data, chart, README written for a desk). Results on
simulated data are illustrative. Each README says what would change on real market data.

## All tools at a glance (desk tools 1–3, advanced projects 4–8, academic work 9–11), [open the live app](https://trading-desk-portfolio-jig5dnftrg2psoct2nutyt.streamlit.app/)
| # | Tool | Desk | What a trader gets | Key techniques |
|---|---|---|---|---|
| 1 | [FICC DV01 hedger](desk_tools/ficc_dv01_hedger.py) | Rates | Bond portfolio → DV01 / duration / convexity → Schatz/Bobl/Bund/Buxl futures to sell, shock P&L | Duration, convexity, CTD futures hedge |
| 2 | [Commodity spread monitor](desk_tools/commo_spread_monitor.py) | Commodities | Forward curve (Brent, TTF, copper, gold, corn), contango/backwardation, calendar spreads, roll yield | Cost of carry, convenience yield, seasonality |
| 3 | [Structured payoff pricer](desk_tools/structured_payoff_pricer.py) | Structured products | Autocall / Phoenix / reverse convertible fair value, greeks, payoff | Monte Carlo (antithetic), barriers, bump & reprice |
| 4 | [OCR trade booking](ocr_trade_booking) | All desks | Ticket screenshot or chat line → blotter row, fat-finger alerts, CSV export | Tesseract OCR, regex parsing, sanity checks |
| 5 | [Yield curve & relative value](yield_curve_forecasting) | Rates | Smoothed EUR curve, level/slope/curvature risk, 1M forecast, 2s10s & 2s5s10s backtests | Nelson-Siegel / Svensson, PCA, Diebold-Li, carry & roll-down |
| 6 | [Power & gas spread engine](commodities_spread_engine) | Power & gas | Clean spark / dark spreads by month, fuel-switch EUA, Winter–Summer backtest | Plant economics, seasonal strips, z-score mean reversion |
| 7 | [Vol surface & delta-hedging](vol_surface_hedging) | Options / vol | 3D implied-vol surface, greeks, hedged P&L by rebalancing frequency | SVI, Black-Scholes, Monte Carlo theta/gamma decomposition |
| 8 | [EUR inflation breakevens](ficc-rates/inflation) | Inflation | Linker vs inflation-swap breakeven by maturity, ZC / YoY swap pricing, CPI surprise P&L | Fisher breakeven, HICPxT seasonality (real Eurostat data), 3M lag forward index |
| 9 | [Rates, yield curve & KRW/USD](academic/fx-rates-macro-won-usd) | Macro / FX (group coursework) | What drives KRW/USD: rate differentials, curve slope, VIX, chip prices (47 % explained) | R Markdown, Python, Newey-West |
| 10 | [Champions League econometrics](academic/champions-league-econometrics) | Econometrics (group coursework) | Model selection and a full battery of specification tests, with a critical review | GRETL, statsmodels, Chow / White / BG tests |
| 11 | [Financial development index](academic/financial-development-pca-index) | Macro (group coursework) | Composite index built from PCA weights, additive vs geometric aggregation | R (FactoMineR), PCA + Varimax |

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Projects by desk
| Desk | Project | Key techniques | Headline |
|---|---|---|---|
| FICC / Rates | [EUR swap curve bootstrapping](ficc-rates/eur-swap-curve-bootstrapping) | €STR OIS + EURIBOR 6M dual curve, cubic spline, no-arb checks | 12 swaps repriced to 0.00 bp |
| FICC / Rates | [EGB duration & convexity hedging](ficc-rates/egb-duration-convexity-hedging) | DV01 / CF futures hedge, steepener/flattener stress, BTP-Bund basis | 97–100% hedge efficiency; spread risk left unhedged |
| FICC / Inflation | [EUR inflation breakevens](ficc-rates/inflation) | Fisher breakeven, HICPxT seasonality, ZC & YoY swaps, 3M indexation lag | Swap vs linker breakeven gap; +10 bp CPI surprise ≈ €9.9k on €10m 5Y |
| Energy | [Brent vol surface & Black-76](energy-power/brent-vol-surface-black76) | IV inversion, skew & term structure, bilinear surface, greeks | Put skew 3.6 → 1.6 vol pts (1M → 1Y) |
| Energy | [3-2-1 crack spread](energy-power/crack-spread-321) | Rolling z-score mean reversion, look-ahead-safe backtest | Sharpe 0.8, 78% hit rate |
| Metals | [Copper-gold cointegration](metals/copper-gold-cointegration) | Engle-Granger, ADF, AR(1) half-life, OOS z-score trading | Half-life 15 days, OOS Sharpe 2.0 |
| Metals | [LME copper cash-3M spread](metals/lme-copper-cash-3m-spread) | Full-carry bound, implied financing, stock-flow signal | Implied financing 1.9% vs SOFR 4.5% |
| Agri | [Dairy SMP cross-market](agri-softs/dairy-smp-cross-market) | EEX/SGX/CME in USD/MT via EURUSD forwards, stale-print filter, Black-76 IV | Call skew, 7% stale prints removed |
| Agri | [Grain basis & storage](agri-softs/grain-basis-storage) | Basis seasonality, cash-and-carry net of storage/financing/shrink | 67% win rate, +2 ¢/bu net |
| Structured products | [Structured payoff pricer](desk_tools/structured_payoff_pricer.py) | Monte Carlo (antithetic), American barrier, bump-and-reprice greeks | Autocall / Phoenix / BRC |
| FICC / Rates | [Yield curve & relative value](yield_curve_forecasting) | Nelson-Siegel / Svensson, PCA, Diebold-Li, DV01-neutral RV | 3 factors = 98.6 % of moves; fly Sharpe 0.41, steepener no edge |
| Power & gas | [Clean spark / dark spread engine](commodities_spread_engine) | Plant margins, fuel switch, Winter–Summer mean reversion | Fuel-switch EUA €42/t; costs eat ~half the gross P&L |
| Options / vol | [Vol surface & delta-hedging](vol_surface_hedging) | SVI fit, greeks, Monte Carlo hedging with costs | Hourly vs weekly hedge: std ÷5.5, costs ×3 |
| Operations / all | [OCR trade booking](ocr_trade_booking) | Tesseract OCR, regex ticket parser, sanity checks | 6/6 sample tickets parsed, EUA fat finger caught |

## Academic projects (Université Paris-Dauphine – PSL)
| Project | Tools | What it shows |
|---|---|---|
| [Interest rates, yield curve & KRW/USD](academic/fx-rates-macro-won-usd) | R Markdown, Python | Rate differentials, curve slope, VIX & chip prices explain 47% of KRW/USD; Newey-West review |
| [Champions League econometrics](academic/champions-league-econometrics) | GRETL, Python (statsmodels) | Model selection, Chow / Fisher / DW / BG / GQ / White tests, plus a critical review of the autocorrelation tests |
| [Financial development index (PCA)](academic/financial-development-pca-index) | R (FactoMineR) | IQR outliers, normalisation, PCA + Varimax, OECD weights, additive vs geometric index |

The academic projects were group coursework; the Python reproductions, critical reviews and the R rewrite are my own.

## Repository layout
```
app.py                    Streamlit entry point (multipage)
desk_tools/               3 Streamlit pages + core pricing libraries (rates, commodities, structured)
ocr_trade_booking/ yield_curve_forecasting/ commodities_spread_engine/ vol_surface_hedging/
                          advanced projects: <module>.py (library + CLI), page.py (Streamlit), README
ficc-rates/ energy-power/ metals/ agri-softs/    desk projects (python <script>.py)
academic/                 university projects (R, GRETL, Python reproductions)
```
