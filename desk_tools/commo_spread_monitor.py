"""Commodities — forward curve, calendar spreads, contango / backwardation and roll P&L."""
import plotly.graph_objects as go
import streamlit as st

from desk_tools.core.commodities import (PRESETS, calendar_spreads, forward_curve, roll_pnl,
                                         roll_yield, structure_label)

st.title("Commodity Spread Monitor")
st.caption("Cost-of-carry forward curve with a convenience-yield term structure and seasonality. "
           "Move the sliders to switch between contango and backwardation and see the roll.")

name = st.selectbox("Market", list(PRESETS))
p = dict(PRESETS[name])
with st.sidebar:
    st.header(f"{name} · curve drivers")
    p["spot"] = st.number_input(f"Spot ({p['unit']})", value=float(p["spot"]))
    p["r"] = st.slider("Funding rate", 0.0, 0.10, p["r"], 0.005, format="%.3f")
    p["u"] = st.slider("Storage cost (yield)", 0.0, 0.15, p["u"], 0.005, format="%.3f")
    p["y0"] = st.slider("Front convenience yield", -0.05, 0.40, p["y0"], 0.01, format="%.2f")
    p["y_inf"] = st.slider("Back convenience yield", -0.05, 0.20, p["y_inf"], 0.01, format="%.2f")
    p["kappa"] = st.slider("Decay speed", 0.1, 5.0, p["kappa"], 0.1)
    p["season"] = st.slider("Seasonal amplitude", 0.0, 0.30, p["season"], 0.01)
    p["peak"] = st.slider("Seasonal peak month", 1, 12, p["peak"])
    months = st.slider("Curve length (months)", 6, 36, 24)
    start_month = st.slider("Current month", 1, 12, 1)

curve = forward_curve(months=months, start_month=start_month, **p)
label = structure_label(curve)
ry = roll_yield(curve)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Structure (M1→M6)", label)
c2.metric("M1", f"{curve['forward'].iloc[0]:,.2f}")
c3.metric("M1-M2", f"{curve['forward'].iloc[0] - curve['forward'].iloc[1]:+,.2f}")
c4.metric("Annualised roll yield (long)", f"{ry:+.1%}")

fig = go.Figure()
fig.add_scatter(x=curve["contract"], y=curve["forward"], mode="lines+markers", name="Forward")
fig.add_hline(y=p["spot"], line_dash="dot", annotation_text="Spot")
fig.update_layout(yaxis_title=p["unit"], height=380, margin=dict(t=20))
st.plotly_chart(fig, width="stretch")

left, right = st.columns(2)
with left:
    st.subheader("Calendar spreads")
    st.dataframe(calendar_spreads(curve).style.format({"value": "{:+,.2f}"}), width="stretch")
with right:
    st.subheader("Roll P&L (static curve)")
    lots = st.number_input("Lots (long, rolled monthly M2→M1)", value=10, step=1)
    lot_size = st.number_input("Lot size (units per lot)", value=1000, step=100)
    rp = roll_pnl(curve, months=12, lots=lots, lot_size=lot_size)
    fig2 = go.Figure(go.Bar(x=rp["month"], y=rp["cum_pnl"]))
    fig2.update_layout(xaxis_title="Months held", yaxis_title="Cumulative roll P&L", height=300,
                       margin=dict(t=10))
    st.plotly_chart(fig2, width="stretch")

st.caption("Long positions earn positive roll in backwardation and pay roll in contango "
           "(the reason index investors bleed in a contango market). Real curves also move: this "
           "view isolates the carry component only.")
