# Trading desk portfolio – Méziane Cherif

ESCP **Master in Finance** · ex-intern on the **EGB desk at Aurel BGC** · co-founder of the Commodities division at Insider (student investment society) ·
former **Pôle France Espoir** fencer. Looking for a **6-month Markets / Trading / Commodities internship from January 2027**.

**▶ [Live desk tools (Streamlit)](https://trading-desk-portfolio-jig5dnftrg2psoct2nutyt.streamlit.app/)** · [LinkedIn](https://www.linkedin.com/in/mezianecherif)

Every project is self-contained (code, simulated or public data, chart, README written for a desk). Results on
simulated data are illustrative. Each README says what would change on real market data.

## Desk tools (Streamlit), [open the live app](https://trading-desk-portfolio-jig5dnftrg2psoct2nutyt.streamlit.app/)
| Tool | What a trader gets |
|---|---|
| [FICC DV01 hedger](desk_tools/ficc_dv01_hedger.py) | Bond portfolio → DV01 / duration / convexity → number of Schatz/Bobl/Bund/Buxl futures to sell, with a shock P&L table |
| [Commodity spread monitor](desk_tools/commo_spread_monitor.py) | Forward curve (Brent, TTF, LME copper, gold, CBOT corn), contango/backwardation, calendar spreads, roll yield |
| [Structured payoff pricer](desk_tools/structured_payoff_pricer.py) | Autocall / Phoenix / reverse convertible: Monte Carlo fair value, greeks, payoff at maturity |

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Projects by desk
| Desk | Project | Key techniques | Headline |
|---|---|---|---|
| FICC / Rates | [EUR swap curve bootstrapping](ficc-rates/eur-swap-curve-bootstrapping) | €STR OIS + EURIBOR 6M dual curve, cubic spline, no-arb checks | 12 swaps repriced to 0.00 bp |
| FICC / Rates | [EGB duration & convexity hedging](ficc-rates/egb-duration-convexity-hedging) | DV01 / CF futures hedge, steepener/flattener stress, BTP-Bund basis | 97–100% hedge efficiency; spread risk left unhedged |
| Energy | [Brent vol surface & Black-76](energy-power/brent-vol-surface-black76) | IV inversion, skew & term structure, bilinear surface, greeks | Put skew 3.6 → 1.6 vol pts (1M → 1Y) |
| Energy | [3-2-1 crack spread](energy-power/crack-spread-321) | Rolling z-score mean reversion, look-ahead-safe backtest | Sharpe 0.8, 78% hit rate |
| Metals | [Copper-gold cointegration](metals/copper-gold-cointegration) | Engle-Granger, ADF, AR(1) half-life, OOS z-score trading | Half-life 15 days, OOS Sharpe 2.0 |
| Metals | [LME copper cash-3M spread](metals/lme-copper-cash-3m-spread) | Full-carry bound, implied financing, stock-flow signal | Implied financing 1.9% vs SOFR 4.5% |
| Agri | [Dairy SMP cross-market](agri-softs/dairy-smp-cross-market) | EEX/SGX/CME in USD/MT via EURUSD forwards, stale-print filter, Black-76 IV | Call skew, 7% stale prints removed |
| Agri | [Grain basis & storage](agri-softs/grain-basis-storage) | Basis seasonality, cash-and-carry net of storage/financing/shrink | 67% win rate, +2 ¢/bu net |
| Structured products | [Structured payoff pricer](desk_tools/structured_payoff_pricer.py) | Monte Carlo (antithetic), American barrier, bump-and-reprice greeks | Autocall / Phoenix / BRC |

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
ficc-rates/ energy-power/ metals/ agri-softs/    desk projects (python <script>.py)
academic/                 university projects (R, GRETL, Python reproductions)
```
