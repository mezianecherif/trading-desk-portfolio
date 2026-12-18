# Dairy: SMP cross-market spreads & implied vol (EEX / SGX / CME)

**Desk relevance:** milk powder trades on three venues, each with its own unit and currency. Arbitrage and hedging
need a clean common basis. The forward FX matters, and stale settlements on illiquid back months produce fake signals.

## What it does
1. **Normalisation to USD/MT.** EEX SMP (EUR/t) is converted with the **EURUSD forward for each delivery month**, not spot. CME NFDM (¢/lb) uses × 2204.62 / 100.
2. **Stale-print filter.** A settle identical to the previous session's, with zero volume, is dropped. This removes 0% of front-month prints and 21% of M6 prints.
3. **Cross-market spreads.** EU−NZ and US−NZ by tenor, with a z-score vs history. |z| > 2 is flagged.
4. **Option-implied vol.** Black-76 IV from EEX option settlements, giving the term structure and the 90/110 skew. Dairy shows a **call skew**, because supply shocks push prices up.

## Results (simulated)
- 202 stale EEX prints removed (6.7%).
- Signal: M2 EU−NZ spread at +2.2σ.
- ATM vol about 21% at M1, falling to about 19% at M5. Call skew of 0.7–1.6 vol points.

![dairy](output/dairy_smp.png)

## Run
```bash
pip install -r requirements.txt
python dairy_smp.py
```
