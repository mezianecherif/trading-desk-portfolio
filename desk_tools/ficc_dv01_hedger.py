"""FICC — EGB DV01 hedger: risk of a bond portfolio and its hedge in Eurex futures."""
from dataclasses import replace

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from desk_tools.core.rates import EUREX_FUTURES, Bond, hedge_contracts, risk, shock_table

st.title("EGB DV01 Hedger")
st.caption("Price an EGB portfolio, get modified duration, convexity and DV01, then size the "
           "Schatz / Bobl / Bund / Buxl hedge and check it under parallel shocks.")

DEFAULT = pd.DataFrame([
    {"bond": "OAT 3.0% 2034", "coupon_%": 3.00, "maturity_y": 7.9, "yield_%": 3.05, "nominal_eur_m": 25.0},
    {"bond": "BTP 3.85% 2035", "coupon_%": 3.85, "maturity_y": 8.6, "yield_%": 3.55, "nominal_eur_m": 10.0},
    {"bond": "DBR 2.6% 2034", "coupon_%": 2.60, "maturity_y": 9.3, "yield_%": 2.55, "nominal_eur_m": -15.0},
])

st.subheader("1 · Portfolio")
st.caption("Negative nominal = short position. Annual coupons, yields to maturity.")
df = st.data_editor(DEFAULT, num_rows="dynamic", width="stretch", key="bonds")
df = df.dropna()
bonds = [Bond(r["bond"], r["coupon_%"] / 100, r["maturity_y"], r["yield_%"] / 100,
              r["nominal_eur_m"] * 1e6) for _, r in df.iterrows() if r["maturity_y"] > 0]
if not bonds:
    st.stop()

rows = []
for b in bonds:
    k = risk(b)
    rows.append({"bond": b.name, "price": k["price"], "mod_duration": k["mod_duration"],
                 "convexity": k["convexity"], "DV01 (EUR/bp)": k["dv01"]})
risk_df = pd.DataFrame(rows)
port_dv01 = risk_df["DV01 (EUR/bp)"].sum()
st.dataframe(risk_df.style.format({"price": "{:.3f}", "mod_duration": "{:.2f}", "convexity": "{:.1f}",
                                   "DV01 (EUR/bp)": "{:,.0f}"}), width="stretch")

c1, c2, c3 = st.columns(3)
mv = sum(r["price"] / 100 * b.notional for r, b in zip(rows, bonds))
c1.metric("Portfolio DV01", f"€{port_dv01:,.0f} / bp")
c2.metric("Market value", f"€{mv / 1e6:,.1f} m")
c3.metric("Position", "Long duration" if port_dv01 > 0 else "Short duration")

st.subheader("2 · Futures hedge")
col_a, col_b = st.columns([2, 1])
fut_name = col_a.selectbox("Hedge instrument", list(EUREX_FUTURES), index=2)
fut = replace(EUREX_FUTURES[fut_name])   # copy: never mutate the shared defaults
with col_b.expander("CTD assumptions"):
    fut.ctd_coupon = st.number_input("CTD coupon %", value=fut.ctd_coupon * 100, step=0.125) / 100
    fut.ctd_maturity = st.number_input("CTD maturity (y)", value=fut.ctd_maturity, step=0.1)
    fut.ctd_yield = st.number_input("CTD yield %", value=fut.ctd_yield * 100, step=0.01) / 100

n = hedge_contracts(port_dv01, fut)
n_round = round(n)
d1, d2, d3 = st.columns(3)
d1.metric("Conversion factor", f"{fut.cf():.4f}")
d2.metric("DV01 per contract", f"€{fut.dv01():,.1f}")
d3.metric("Hedge", f"{'SELL' if n_round < 0 else 'BUY'} {abs(n_round)} lots",
          help=f"Exact ratio: {n:,.2f} contracts")

st.subheader("3 · Parallel shocks (full revaluation)")
shocks = st.multiselect("Shocks (bp)", [-50, -25, -10, 10, 25, 50], default=[-50, -25, -10, 10, 25, 50])
table = pd.DataFrame(shock_table(bonds, fut, n_round, shocks_bp=sorted(shocks)))
st.dataframe(table.style.format({"portfolio_pnl": "€{:,.0f}", "hedge_pnl": "€{:,.0f}",
                                 "net_pnl": "€{:,.0f}"}), width="stretch")
fig = go.Figure()
fig.add_bar(x=table["shock_bp"], y=table["portfolio_pnl"], name="Portfolio")
fig.add_bar(x=table["shock_bp"], y=table["hedge_pnl"], name=f"Hedge ({n_round} {fut_name.split()[0]})")
fig.add_scatter(x=table["shock_bp"], y=table["net_pnl"], name="Net", mode="lines+markers")
fig.update_layout(barmode="relative", xaxis_title="Parallel shock (bp)", yaxis_title="P&L (EUR)",
                  height=420, margin=dict(t=20))
st.plotly_chart(fig, width="stretch")
st.caption("The net residual comes from lot rounding, convexity mismatch between the portfolio and "
           "the CTD, and (in real life) basis and spread risk, which a single-factor DV01 hedge "
           "does not remove.")
