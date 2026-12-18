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
        "Pick a tool in the menu. All data are simulated or user inputs: no market-data licence needed.\n\n"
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
})
pg.run()
