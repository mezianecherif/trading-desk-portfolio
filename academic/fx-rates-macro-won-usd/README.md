# Interest rates, the yield curve and KRW/USD (2011–2020)

*Université Paris-Dauphine – PSL, L3 macro-finance project (May 2025). group project (2 students).* The Python reproduction and critical review are my own additions.
Full report (French, R Markdown → HTML) available on request.
This repo adds a Python reproduction, `fx_analysis.py`.

**Desk relevance:** an FX / rates desk question: do rate differentials and curve shape drive an EM currency, or do global
risk appetite and the terms of trade dominate? Korea is a good case: a high-beta EM currency and a large semiconductor exporter.

## Data (monthly, Jan 2011 – Jan 2020, 109 obs) – `data/krw_usd_rates_2011_2020.csv`
KRW per USD (FRED); Korean yields at 3m/1y/3y/5y/10y (Bank of Korea); US yields (FRED); VIX; Korean integrated-circuit export price index (BoK).

## Findings
| Model (OLS, KRW per USD) | Key coefficient | R² |
|---|---|---|
| Korean yields, one maturity at a time | −19 (3m) to −26 (10y), all t > 3.7 | 0.12 → 0.25 |
| Korean slope (10y − 1y) | −64 (t = −4.9): steeper curve → stronger won | 0.18 |
| KR − US 1y differential | −11.5 (t = −4.1) | 0.14 |
| **1y differential + VIX + chip prices** (chosen) | diff −8.7, VIX **+2.7**, chip prices **−1.0** | **0.47** |

- Higher Korean rates and a steeper Korean curve go with a **stronger won**: the uncovered interest parity (UIP) puzzle / carry logic, not UIP itself.
- The won **weakens when the VIX rises** (risk-off flows into the dollar) and **strengthens with semiconductor prices** (terms of trade).
- Rolling 6/12/18-month correlations change sign: the relationship is regime-dependent.

## Critical review (added in the Python reproduction)
- The residual Durbin-Watson of the chosen model is **0.31**: strong autocorrelation, consistent with a near-unit-root exchange rate in levels. With **Newey-West** standard errors, VIX (t = 2.4) and chip prices (t = −3.5) stay significant. The rate differential drops to **t = −1.9** (borderline).
- Next steps: regress *changes* (or use an error-correction model), test cointegration of KRW with the differential, and add the US dollar index (DXY) / KRW-JPY as controls.

## Run
```bash
pip install -r requirements.txt
python fx_analysis.py       # reproduces every regression of the report + Newey-West check, chart in output/
```
![krw](output/krw_usd.png)
