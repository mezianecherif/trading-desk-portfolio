# Corn basis seasonality & the storage (cash-and-carry) trade

**Desk relevance:** grain merchants make money on **basis and carry**, not on the futures level. At harvest the basis is
weak (elevators are full). Buying cash, selling deferred futures and storing captures the seasonal recovery plus the carry.

## What it does
- Simulates 15 marketing years (Sep–Aug) of daily basis: seasonal trough in late October, crop-size shocks, and OU local noise.
- Seasonal profile by week (median and 10–90% band).
- Storage trade: buy cash and sell July futures on 20 October, unwind on 15 June.
  `Net = basis gain + futures carry − storage (1.5¢/bu/month) − financing (5%) − shrink (0.5%)`.

## Results (simulated)
| Win rate | Avg net capture | Worst season | On 500k bu |
|---|---|---|---|
| 67% | +2.0 ¢/bu | −15.6 ¢/bu | ~$10k / season |

The trade is driven by the **entry basis**: weak-basis harvests (−40 ¢ or below) give the best seasons. With the
financing cost (~15 ¢/bu), the trade only works when the carry is wide. That is exactly why merchants watch the Jul–Dec spread.

![basis](output/grain_basis.png)

## Run
```bash
pip install -r requirements.txt
python grain_basis.py
```

## Next steps
Real USDA AMS / DTN basis data, an entry rule conditioned on basis percentile and carry as a % of full carry, and an optimal exit date.
