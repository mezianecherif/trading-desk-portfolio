"""Streamlit page: OCR trade booking."""
import pandas as pd
import streamlit as st
from PIL import Image

from ocr_trade_booking.ocr_booker import (PRODUCTS, SAMPLES, blotter_csv, make_samples, ocr_image,
                                          parse_text, tesseract_available)

st.title("OCR Trade Booking")
st.caption("Screenshot, chat line or PDF confirmation → structured blotter row, with fat-finger "
           "checks before anything is booked.")

if not (SAMPLES / "ib_chat.png").exists():
    make_samples()

engine = "Tesseract" if tesseract_available() else "fallback (Tesseract not installed: sample text)"
st.sidebar.markdown(f"**OCR engine:** {engine}")
source = st.radio("Ticket source", ["Sample screenshot", "Upload an image", "Paste chat text"],
                  horizontal=True)

text, origin = "", ""
if source == "Sample screenshot":
    name = st.selectbox("Sample", ["ib_chat.png", "whatsapp.png", "confirmation.png"],
                        format_func=lambda n: {"ib_chat.png": "Broker chat (gas, power, carbon)",
                                               "whatsapp.png": "WhatsApp (EGB rates)",
                                               "confirmation.png": "Trade confirmation (crude)"}[n])
    img = Image.open(SAMPLES / name)
    st.image(img, width="stretch")
    text, origin = ocr_image(img)
elif source == "Upload an image":
    up = st.file_uploader("Ticket screenshot (PNG / JPG)", type=["png", "jpg", "jpeg"])
    if up:
        img = Image.open(up)
        st.image(img, width="stretch")
        try:
            text, origin = ocr_image(img)
        except RuntimeError as e:
            st.warning(str(e))
else:
    text = st.text_area("Chat / ticket text (one trade per line)", height=140,
                        value="Bought 50k TTF Cal27 @ 34.25 vs Shell\n"
                              "Sell 20M Bund 2035 @ 2.58% with DB\n"
                              "Buy 2bn OAT 2034 @ 4.40% with BNP")
    origin = "typed text"

if text:
    with st.expander(f"Extracted text ({origin})", expanded=False):
        st.code(text)
    trades = parse_text(text)
    if not trades:
        st.info("No line with an '@ price' was found. Format: side, size, product, tenor @ price, cpty.")
    else:
        df = pd.DataFrame([t.row() for t in trades]).drop(columns=["raw"])
        n_bad = int((df.status != "OK").sum())
        c1, c2, c3 = st.columns(3)
        c1.metric("Tickets parsed", len(df))
        c2.metric("Clean", len(df) - n_bad)
        c3.metric("To check", n_bad)

        def colour(row):
            c = {"OK": "", "CHECK": "background-color:#fde2e1", "INCOMPLETE": "background-color:#fff3cd"}
            return [c[row.status]] * len(row)

        st.dataframe(df.style.apply(colour, axis=1).format({"notional": "{:,.0f}", "price": "{:g}"},
                                                             na_rep="–"), width="stretch")
        for t in trades:
            for a in t.alerts:
                st.error(f"{t.side} {t.product} {t.tenor} @ {t.price:g}: {a}")
        st.download_button("Export blotter (CSV)", blotter_csv(trades), file_name="blotter.csv",
                           mime="text/csv")

with st.expander("Reference ranges used by the sanity checks"):
    st.dataframe(pd.DataFrame([{"product": k, "family": v[1], "price unit": v[2],
                                "price range": f"{v[3][0]:g} – {v[3][1]:g}", "ref mid": v[6],
                                "max size": f"{v[5]:,.0f} {v[4]}"} for k, v in PRODUCTS.items()]),
                 width="stretch", hide_index=True)
st.caption("Illustrative limits; a desk would read live mids and limits from its risk system and "
           "send clean tickets straight to the booking API.")
