# OCR trade booking: screenshot to blotter, with fat-finger checks

**Desk relevance:** voice and chat trades still reach the desk as Bloomberg/IB chat lines, WhatsApp messages
and PDF confirmations, and someone re-types them into the booking system. That is slow, and it is where
fat-finger errors come from. This tool reads the ticket, structures it and stops the obvious errors
before booking.

## What it does
- **OCR:** Tesseract via `pytesseract`, after Pillow preprocessing: grayscale, dark chat themes inverted, ×2 upscale, autocontrast, binarisation.
- **Fallback:** without the Tesseract binary, the bundled samples are read from the ticket text embedded in their PNG metadata, and the app says so. Free text (a pasted chat) is always parsed directly.
- **Parser** (regex), from one line per trade to the fields:
  - `Side | Product | Notional | Price | Tenor | Counterparty | Timestamp`;
  - sizes are understood as `50k`, `5M`, `3bn`, `10 lots`, `25k MWh`;
  - tenors as `Cal27`, `Q1-27`, `Win-27`, `Dec26`, `2034`, `10y`;
  - bond prices as yields when written with `%`;
  - timestamps are never mistaken for sizes.
- **Sanity checks:**
  - missing fields;
  - price outside the product's range;
  - price more than 15 % away from the reference mid, or a yield more than 75 bp away;
  - size above the desk limit.
  - Results are colour-coded `OK` / `CHECK` / `INCOMPLETE`, with one alert per problem.
- **Blotter export** to CSV in one click.
- **Samples:** `samples/` holds three generated tickets, a dark broker chat (gas, power, carbon), a WhatsApp chat (EGB rates) and a trade confirmation (crude). Regenerate them with `--make-samples`.

## Results on the samples
| Ticket | Parsed | Flag |
|---|---|---|
| `Bought 50k TTF Cal27 @ 34.25 vs Shell` | BUY 50,000 MWh TTF Cal27 @ 34.25, Shell | OK |
| `Sold 25k MWh DE Base Q1-27 @ 96.40 vs Uniper` | SELL 25,000 MWh power Q1-27 @ 96.40, Uniper | OK |
| `Buy 100k EUA Dec26 @ 342.5 vs Vitol` | BUY 100,000 t EUA Dec26 @ 342.5, Vitol | **price outside 40–150 €/t** (fat finger for 34.25?) |
| `Buy 5M OAT 2034 @ 3.12% with BNP` | BUY €5M OAT 2034 @ 3.12 %, BNP | OK |
| `Sell 20M Bund 2035 @ 2.58% with DB` | SELL €20M Bund 2035 @ 2.58 %, DB | OK |
| `We SOLD 300k bbl Brent Mar27 @ 73.80 to Trafigura` | SELL 300,000 bbl Brent Mar27 @ 73.80, Trafigura | OK |

With Tesseract 5.5 installed, the OCR output parses to exactly the same blotter as the embedded text on all three images.

## Streamlit
The **OCR Trade Booking** page has three modes: pick a sample screenshot, upload your own image, or paste chat text. You get the extracted text, a colour-coded blotter, the alerts and a CSV download.
On Streamlit Cloud, `packages.txt` installs Tesseract, so the page runs real OCR.

## Run
```bash
pip install -r requirements.txt          # + brew install tesseract  (or apt install tesseract-ocr)
python ocr_trade_booking/ocr_booker.py --make-samples ocr_trade_booking/samples/*.png
python ocr_trade_booking/ocr_booker.py --text "Bought 50k TTF Cal27 @ 34.25 vs Shell" --out blotter.csv
```

## Next steps
- Read live reference mids and limits from the risk system instead of the static table.
- Map counterparties to legal entities, with a credit-limit check.
- Send clean tickets straight to the booking API, keeping a human click for anything flagged.
- For messy real screenshots, add layout detection (one chat bubble = one ticket) and a confidence score from Tesseract's per-word output.
