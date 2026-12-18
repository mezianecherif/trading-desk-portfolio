# EGB duration & convexity hedging with Eurex futures

**Desk relevance:** on an EGB desk, inventory is hedged by bucket with Schatz / Bobl / Bund futures.
What remains is curve risk, convexity and above all the country spread, which the futures do not hedge.

## What it does
- **Portfolio.** €100m face across DBR, OBL, FRTR and BTPS. The script computes each bond's DV01, its convexity, and a *beta-adjusted* DV01 (OATs and BTPs move more than Bunds).
- **Futures DV01.** `DV01_CTD / conversion factor`. Contracts are allocated by maturity bucket (FGBS < 3.5Y < FGBM < 6.5Y < FGBL).
- **Stress test.** Parallel shocks of ±25/50 bp, plus 2s10s steepeners and flatteners pivoting at 6Y.
- **Basis risk.** A BTP-Bund spread widening with Bunds unchanged.

## Results
| Scenario | Unhedged P&L | Net after hedge | Hedge efficiency |
|---|---|---|---|
| Parallel +50 bp | −€2.94m | +€4k | ~100% (residual = convexity) |
| Steepener +50 bp | −€0.70m | +€23k | 97% (bucket mismatch) |
| BTP-Bund +25 bp | −€206k | −€206k | **0%: futures do not hedge spread risk** |

Hedge: sell 413 FGBL, 182 FGBM and 273 FGBS.

![stress](output/stress_test.png)

## Run
```bash
pip install -r requirements.txt
python hedge.py
```
An interactive version of the hedge calculator is in [`desk_tools/`](../../desk_tools) (Streamlit).

## Next steps
Real CTD selection (implied repo / gross basis), key-rate DV01s, and BTP futures (FBTP) to hedge the spread leg.
