"""Trading desk tools: run everything with `streamlit run app.py`."""
import streamlit as st

st.set_page_config(page_title="Desk Tools · Méziane Cherif", page_icon="📈", layout="wide")


def home() -> None:
    st.title("Trading Desk Tools")
    st.markdown(
        "Small, fast tools built the way a desk uses them: a few inputs, the number you need, "
        "and a chart to sanity-check it.\n\n"
        "- **EGB DV01 Hedger**: duration, convexity, DV01 and Bund/Bobl/Schatz hedge under shocks\n"
        "- **Commodity Spread Monitor**: forward curves, calendar spreads, contango/backwardation, roll P&L\n"
        "- **Structured Payoff Pricer**: Autocall, Phoenix and BRC fair value and Greeks by Monte Carlo\n\n"
        "**Advanced projects**\n\n"
        "- **OCR Trade Booking**: ticket screenshot or chat line to blotter row, with fat-finger checks\n"
        "- **Yield Curve**: Nelson-Siegel / Svensson, PCA (level, slope, curvature), Diebold-Li forecast, "
        "2s10s and 2s5s10s relative value with carry & roll-down\n"
        "- **Power & Gas Spreads**: clean spark / dark spreads, fuel switch, Winter-Summer backtest\n"
        "- **Vol Surface & Delta-Hedging**: SVI surface, greeks, Monte Carlo hedging P&L (theta vs gamma)\n"
        "- **EUR Inflation Breakevens**: linker vs inflation-swap breakevens, HICPxT seasonality (real Eurostat "
        "data), ZC and YoY swaps, CPI surprise P&L\n\n"
        "Pick a tool in the menu. All data are simulated or user inputs (except the real HICP history "
        "used by the inflation page): no market-data licence needed.\n\n"
        "Méziane Cherif · ESCP Master in Finance · "
        "[LinkedIn](https://www.linkedin.com/in/mezianecherif)"
    )


pg = st.navigation({
    "": [st.Page(home, title="Home", icon="🏠", default=True)],
    "Desk tools": [
        st.Page("desk_tools/ficc_dv01_hedger.py", title="EGB DV01 Hedger", icon="📉"),
        st.Page("desk_tools/commo_spread_monitor.py", title="Commodity Spread Monitor", icon="🛢️"),
        st.Page("desk_tools/structured_payoff_pricer.py", title="Structured Payoff Pricer", icon="🧮"),
    ],
    "Advanced projects": [
        st.Page("ocr_trade_booking/page.py", title="OCR Trade Booking", icon="🧾",
                url_path="ocr_trade_booking"),
        st.Page("yield_curve_forecasting/page.py", title="Yield Curve & RV", icon="📈",
                url_path="yield_curve"),
        st.Page("commodities_spread_engine/page.py", title="Power & Gas Spreads", icon="⚡",
                url_path="power_gas_spreads"),
        st.Page("vol_surface_hedging/page.py", title="Vol Surface & Delta-Hedging", icon="🌋",
                url_path="vol_surface_hedging"),
        st.Page("ficc-rates/inflation/page.py", title="EUR Inflation Breakevens", icon="🌡️",
                url_path="inflation"),
    ],
})
pg.run()
