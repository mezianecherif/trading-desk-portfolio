"""OCR trade booking: turn a ticket screenshot, chat line or confirmation into a blotter row.

Pipeline
    image -> preprocessing (Pillow) -> Tesseract OCR -> regex parser -> sanity checks -> blotter CSV

If Tesseract is not installed, `ocr_image` falls back to the ticket text embedded in the PNG
metadata of the bundled samples (clearly flagged as "fallback"), and free text can always be
parsed directly. Nothing here needs an API key.

    python ocr_trade_booking/ocr_booker.py --make-samples
    python ocr_trade_booking/ocr_booker.py ocr_trade_booking/samples/*.png
    python ocr_trade_booking/ocr_booker.py --text "Bought 50k TTF Cal27 @ 34.25 vs Shell"
"""
from __future__ import annotations

import argparse
import csv
import io
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageStat, PngImagePlugin

HERE = Path(__file__).resolve().parent
SAMPLES = HERE / "samples"
BLOTTER_FIELDS = ["side", "product", "notional", "unit", "price", "price_kind", "tenor",
                  "counterparty", "timestamp", "status", "alerts", "raw"]

# --------------------------------------------------------------------------- #
# Reference data: what a sane price / size looks like for each product family
# (illustrative desk limits; a real desk reads these from its risk system)
# --------------------------------------------------------------------------- #
PRODUCTS = {
    # key: (regex, family, price unit, price range, notional unit, max notional, reference mid)
    "TTF":   (r"\bTTF\b", "EU gas", "EUR/MWh", (10, 150), "MWh", 2_000_000, 34.0),
    "NBP":   (r"\bNBP\b", "UK gas", "p/therm", (40, 400), "therm", 20_000_000, 85.0),
    "POWER": (r"\b(?:DE|FR|GER|German|French)\s*(?:Power|Base|Peak|BL|PK)\b|\bEEX\b",
              "EU power", "EUR/MWh", (20, 300), "MWh", 1_000_000, 85.0),
    "EUA":   (r"\bEUAs?\b", "Carbon", "EUR/t", (40, 150), "t", 1_000_000, 72.0),
    "BRENT": (r"\bBrent\b", "Crude", "USD/bbl", (40, 150), "bbl", 5_000_000, 74.0),
    "WTI":   (r"\bWTI\b", "Crude", "USD/bbl", (35, 145), "bbl", 5_000_000, 70.0),
    "OAT":   (r"\bOATs?\b", "EGB (FR)", "yield %", (-1.0, 8.0), "EUR", 250_000_000, 3.15),
    "BUND":  (r"\bBunds?\b|\bDBR\b", "EGB (DE)", "yield %", (-1.0, 7.0), "EUR", 250_000_000, 2.55),
    "BTP":   (r"\bBTPs?\b", "EGB (IT)", "yield %", (-0.5, 9.0), "EUR", 150_000_000, 3.70),
}
# Product families whose price is a yield when quoted with a "%" (bonds)
YIELD_FAMILIES = {"OAT", "BUND", "BTP"}
DEVIATION_ALERT = 0.15        # price more than 15 % away from the reference mid
YIELD_DEVIATION_BP = 75       # bond yield more than 75 bp away from the reference

MULT = {"k": 1e3, "K": 1e3, "m": 1e6, "M": 1e6, "mm": 1e6, "MM": 1e6, "bn": 1e9, "b": 1e9, "B": 1e9}

RE_SIDE = re.compile(r"\b(bought|buy|buys|bot|b|long|sold|sell|sells|sld|s|short)\b", re.I)
RE_SIZE = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*(mm|MM|bn|[kKmMbB])?\s*(lots?|mw|MW|mwh|MWh|bbls?|t|therms?)?(?![\w.])")
RE_PRICE = re.compile(r"@\s*([-+]?\d+(?:[.,]\d+)?)\s*(%)?")
RE_TENOR = re.compile(
    r"\b(Cal[- ]?\d{2}|Q[1-4][- ]?\d{2}|(?:Win|Sum|Wi|Su)[- ]?\d{2}|"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[- ]?\d{2}|"
    r"20[2-6]\d|\d{1,2}[yY]|Day[- ]?ahead|DA|BOM|MA)\b", re.I)
RE_CPTY = re.compile(r"\b(?:vs\.?|with|cpty|counterparty|from|to)\s*:?\s+([A-Z][\w&.\-]*(?:\s+[A-Z][\w&.\-]*)?)")
RE_TIME = re.compile(r"\b(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?|\d{1,2}:\d{2}(?::\d{2})?)\b")


@dataclass
class Trade:
    side: str = ""
    product: str = ""
    notional: float | None = None
    unit: str = ""
    price: float | None = None
    price_kind: str = ""
    tenor: str = ""
    counterparty: str = ""
    timestamp: str = ""
    status: str = "OK"
    alerts: list[str] = field(default_factory=list)
    raw: str = ""

    def row(self) -> dict:
        d = asdict(self)
        d["alerts"] = " | ".join(self.alerts)
        return d


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #
def _num(s: str) -> float:
    return float(s.replace(",", "."))


def _product(line: str) -> str:
    for key, (rx, *_rest) in PRODUCTS.items():
        if re.search(rx, line, re.I):
            return key
    return ""


def parse_line(line: str, default_time: str = "") -> Trade | None:
    """One ticket line -> Trade, or None when the line carries no '@ price'."""
    line = " ".join(line.replace("|", " ").split())
    pm = RE_PRICE.search(line)
    if not pm:
        return None
    t = Trade(raw=line)
    sm = RE_SIDE.search(line[: pm.start()])
    if sm:
        t.side = "BUY" if sm.group(1).lower() in {"bought", "buy", "buys", "bot", "b", "long"} else "SELL"
    t.product = _product(line)
    t.price = _num(pm.group(1))
    is_yield = bool(pm.group(2)) or t.product in YIELD_FAMILIES and abs(t.price) < 15
    t.price_kind = "yield %" if is_yield else (PRODUCTS[t.product][2] if t.product else "")

    # size: the first number before the price that is not part of a tenor / year
    head = line[: pm.start()]
    tenors = [m.span() for m in RE_TENOR.finditer(head)] + [m.span() for m in RE_TIME.finditer(head)]
    for m in RE_SIZE.finditer(head):
        if any(a <= m.start() < b or a < m.end() <= b for a, b in tenors):
            continue
        n, mult, unit = m.groups()
        t.notional = _num(n) * MULT.get(mult or "", 1)
        unit = (unit or "").lower().rstrip("s")
        t.unit = {"lot": "lots", "mw": "MW", "mwh": "MWh", "bbl": "bbl", "therm": "therm",
                  "t": "t"}.get(unit, PRODUCTS[t.product][4] if t.product else "")
        break
    tm = RE_TENOR.search(line)
    t.tenor = tm.group(1).replace(" ", "") if tm else ""
    cm = RE_CPTY.search(line[pm.end():]) or RE_CPTY.search(line)
    t.counterparty = cm.group(1).strip(" .") if cm else ""
    ts = RE_TIME.search(line)
    t.timestamp = ts.group(1) if ts else default_time
    return t


def parse_text(text: str, default_time: str = "") -> list[Trade]:
    default_time = default_time or datetime.now().strftime("%Y-%m-%d %H:%M")
    trades = []
    for line in text.splitlines():
        t = parse_line(line, default_time)
        if t:
            sanity_check(t)
            trades.append(t)
    return trades


# --------------------------------------------------------------------------- #
# Sanity checks: the "fat finger" filter before anything reaches the risk system
# --------------------------------------------------------------------------- #
def sanity_check(t: Trade, ref_mid: dict[str, float] | None = None) -> Trade:
    t.alerts = []
    for name, value in (("side", t.side), ("product", t.product), ("size", t.notional),
                        ("price", t.price)):
        if value in ("", None):
            t.alerts.append(f"missing {name}")
    if t.product and t.price is not None:
        _rx, _fam, _unit, (lo, hi), _nu, max_notional, mid = PRODUCTS[t.product]
        mid = (ref_mid or {}).get(t.product, mid)
        if t.product in YIELD_FAMILIES and t.price_kind != "yield %":
            pass  # clean price of a bond: no range check here
        elif not lo <= t.price <= hi:
            t.alerts.append(f"price {t.price:g} outside [{lo:g}, {hi:g}] {_unit}")
        elif t.price_kind == "yield %":
            dev_bp = abs(t.price - mid) * 100
            if dev_bp > YIELD_DEVIATION_BP:
                t.alerts.append(f"yield {dev_bp:.0f} bp away from ref {mid:g}%")
        elif abs(t.price / mid - 1) > DEVIATION_ALERT:
            t.alerts.append(f"price {abs(t.price / mid - 1):.0%} away from ref mid {mid:g}")
        if t.notional and t.unit not in {"lots", "MW"} and t.notional > max_notional:
            t.alerts.append(f"size {t.notional:,.0f} above limit {max_notional:,.0f}")
    if any(a.startswith("missing") for a in t.alerts):
        t.status = "INCOMPLETE"
    elif t.alerts:
        t.status = "CHECK"
    else:
        t.status = "OK"
    return t


# --------------------------------------------------------------------------- #
# OCR
# --------------------------------------------------------------------------- #
def preprocess(img: Image.Image) -> Image.Image:
    """Grayscale, invert dark themes, upscale x2 and binarise: Tesseract likes black on white."""
    g = ImageOps.grayscale(img)
    if ImageStat.Stat(g).mean[0] < 128:              # dark chat theme -> invert
        g = ImageOps.invert(g)
    g = g.resize((g.width * 2, g.height * 2), Image.LANCZOS)
    g = ImageOps.autocontrast(g)
    return g.point(lambda p: 255 if p > 150 else 0)


def tesseract_available() -> bool:
    try:
        import pytesseract
        pytesseract.get_tesseract_version()
        return True
    except Exception:  # noqa: BLE001 - binary missing, wrong path, import error...
        return False


def ocr_image(src) -> tuple[str, str]:
    """Return (text, engine). engine is 'tesseract' or 'fallback: embedded text'."""
    img = Image.open(src) if not isinstance(src, Image.Image) else src
    if tesseract_available():
        import pytesseract
        text = pytesseract.image_to_string(preprocess(img), config="--psm 6")
        return text, "tesseract"
    embedded = img.info.get("ticket_text", "")
    if embedded:
        return embedded, "fallback: embedded text (Tesseract not installed)"
    raise RuntimeError("Tesseract is not installed and the image carries no embedded text: "
                       "install it (brew install tesseract / apt install tesseract-ocr) "
                       "or paste the ticket text instead.")


def blotter_csv(trades: list[Trade]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=BLOTTER_FIELDS)
    w.writeheader()
    for t in trades:
        w.writerow(t.row())
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# Sample tickets (3 styles: broker chat, WhatsApp, PDF confirmation)
# --------------------------------------------------------------------------- #
SAMPLE_TICKETS = {
    "ib_chat.png": dict(
        bg="#0b1220", fg="#e6edf3", accent="#f2a93b", title="IB CHAT  |  Gas & Power desk",
        lines=["09:14 JDOE (Broker): Bought 50k TTF Cal27 @ 34.25 vs Shell",
               "09:16 JDOE (Broker): Sold 25k MWh DE Base Q1-27 @ 96.40 vs Uniper",
               "09:21 JDOE (Broker): Buy 100k EUA Dec26 @ 342.5 vs Vitol"]),
    "whatsapp.png": dict(
        bg="#e5ddd5", fg="#111111", accent="#dcf8c6", title="WhatsApp  -  Rates sales",
        lines=["10:02 Buy 5M OAT 2034 @ 3.12% with BNP",
               "10:05 Sell 20M Bund 2035 @ 2.58% with DB",
               "10:07 ok done, pls book"]),
    "confirmation.png": dict(
        bg="#ffffff", fg="#1a1a1a", accent="#1f4e79", title="TRADE CONFIRMATION  -  Ref 77812",
        lines=["Trade date: 2026-12-18 14:32",
               "We SOLD 300k bbl Brent Mar27 @ 73.80 to Trafigura",
               "Settlement: T+2   Desk: Crude"]),
}


def _font(size: int):
    for name in ("DejaVuSansMono.ttf", "Menlo.ttc", "Courier New.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def make_samples(out_dir: Path = SAMPLES) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, s in SAMPLE_TICKETS.items():
        w, h = 1100, 120 + 70 * len(s["lines"])
        img = Image.new("RGB", (w, h), s["bg"])
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, w, 60], fill=s["accent"])
        title_fg = "#ffffff" if name == "confirmation.png" else "#111111"
        d.text((24, 14), s["title"], font=_font(28), fill=title_fg)
        for i, line in enumerate(s["lines"]):
            y = 90 + 70 * i
            if name == "whatsapp.png":
                d.rounded_rectangle([20, y - 10, w - 20, y + 48], radius=14, fill=s["accent"])
            d.text((36, y), line, font=_font(26), fill=s["fg"])
        meta = PngImagePlugin.PngInfo()
        meta.add_text("ticket_text", "\n".join(s["lines"]))
        p = out_dir / name
        img.save(p, pnginfo=meta)
        paths.append(p)
    return paths


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="*", help="ticket images (PNG/JPG)")
    ap.add_argument("--text", help="parse this ticket text instead of an image")
    ap.add_argument("--make-samples", action="store_true", help="(re)generate samples/*.png")
    ap.add_argument("--out", default="", help="write the blotter to this CSV")
    args = ap.parse_args()
    if args.make_samples:
        for p in make_samples():
            print("sample:", p.relative_to(HERE.parent))
    trades: list[Trade] = []
    if args.text:
        trades += parse_text(args.text)
    for path in args.images:
        text, engine = ocr_image(path)
        print(f"{Path(path).name}: {engine}")
        trades += parse_text(text)
    if not trades:
        return
    for t in trades:
        flag = "OK " if t.status == "OK" else "!! "
        print(f"{flag}{t.side:<4} {t.notional or 0:>14,.0f} {t.unit:<5} {t.product:<6} {t.tenor:<8} "
              f"@ {t.price:<8g} {t.counterparty:<10} {'; '.join(t.alerts)}")
    if args.out:
        Path(args.out).write_text(blotter_csv(trades), encoding="utf-8")
        print("blotter ->", args.out)


if __name__ == "__main__":
    main()
