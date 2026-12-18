# LME copper cash-to-3M spread: carry, structure and stock-flow signal

**Desk relevance:** the LME is quoted against the 3-month date. Brokers and trading houses live on
"borrowing" and "lending" the cash-3M spread. Backwardation signals physical tightness.

## What it does
- **Full-carry ceiling.** 3M − cash ≤ cash × (financing rate + storage) × 91/360. Contango cannot exceed it without a cash-and-carry arbitrage.
- Classifies the curve as contango or backwardation, and backs out the **implied financing rate** from the spread.
- **Stock-flow signal.** LME warrant cancellations come in waves. If stocks fell by more than 10 kt over 20 days, *borrow* (long cash / short 3M). If they rose, *lend*. The signal is traded the next day.

## Results (simulated)
- Structure: 57% of days in contango, 43% in backwardation. Correlation between stocks and the spread is 0.84.
- Implied financing in contango is **1.9%**, against SOFR at 4.5%. The market sits far below full carry, i.e. the tightness is priced in.
- Stock-flow signal: +$1,521/t cumulative, Sharpe 2.3 on simulated data. Expect much less on real data.

![cash3m](output/cash_3m.png)

## Run
```bash
pip install -r requirements.txt
python cash_3m.py
```

## Next steps
Real LME data (cash, 3M, on-warrant and cancelled stocks), tom-next spreads, and lending-rule caps on backwardation.
