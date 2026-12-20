"""Streamlit page: clean spark / dark spreads, seasonality and Winter-Summer backtest."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from commodities_spread_engine.spreads import (backtest_mean_reversion, default_curves, seasonal_strips,
                                               simulate_spread_history, spreads_table)

st.title("Power & Gas Spread Engine")
st.caption("Forward curves for power, TTF gas, EUA carbon and API2 coal; clean spark and dark "
           "spreads by month; and a Winter–Summer calendar-spread mean-reversion backtest.")

with st.sidebar:
    st.header("Curves")
    months = st.slider("Curve length (months)", 12, 24, 24)
    power = st.slider("Power baseload level (€/MWh)", 40.0, 200.0, 88.0, 1.0)
    power_w = st.slider("Power winter premium", 0.0, 0.5, 0.22, 0.01)
    gas = st.slider("TTF level (€/MWh)", 10.0, 100.0, 34.0, 0.5)
    gas_w = st.slider("TTF winter premium", 0.0, 0.5, 0.15, 0.01)
    eua = st.slider("EUA (€/t)", 30.0, 150.0, 72.0, 1.0)
    coal = st.slider("API2 coal ($/t)", 60.0, 250.0, 110.0, 1.0)
    st.header("Plants")
    eff_g = st.slider("CCGT efficiency", 0.40, 0.62, 0.55, 0.01)
    eff_c = st.slider("Coal efficiency", 0.30, 0.46, 0.38, 0.01)

curves = default_curves(months, power_level=power, power_winter=power_w, gas_level=gas,
                        gas_winter=gas_w, eua_level=eua, coal_level=coal)
t = spreads_table(curves, ccgt={"efficiency": eff_g, "ef_thermal": 0.202},
                  coal={"efficiency": eff_c, "ef_thermal": 0.341})

tab1, tab2 = st.tabs(["Spreads & seasonality", "Winter–Summer backtest"])
with tab1:
    front = t.iloc[:12]
    c = st.columns(4)
    c[0].metric("Cal clean spark (avg)", f"{front.clean_spark.mean():+.2f} €/MWh")
    c[1].metric("Cal clean dark (avg)", f"{front.clean_dark.mean():+.2f} €/MWh")
    c[2].metric("Fuel-switch EUA (avg)", f"{front.switch_eua.mean():.0f} €/t")
    c[3].metric("Runs first (merit order)", "Gas" if eua > front.switch_eua.mean() else "Coal")
    fig = go.Figure()
    for col, name in (("power", "Power"), ("gas", "TTF gas"), ("coal_eur_mwh", "Coal (€/MWh th)")):
        fig.add_scatter(x=t.index, y=t[col], name=name, mode="lines+markers")
    fig.add_scatter(x=t.index, y=t["eua"], name="EUA (€/t, rhs)", yaxis="y2", line=dict(dash="dot"))
    fig.update_layout(yaxis_title="€/MWh", yaxis2=dict(title="€/t", overlaying="y", side="right"),
                      height=360, margin=dict(t=20), legend=dict(orientation="h"))
    st.plotly_chart(fig, width="stretch")
    fig2 = go.Figure()
    fig2.add_bar(x=t.index, y=t.clean_spark, name="Clean spark (CCGT)")
    fig2.add_bar(x=t.index, y=t.clean_dark, name="Clean dark (coal)")
    fig2.add_hline(y=0, line_color="black")
    fig2.update_layout(barmode="group", yaxis_title="€/MWh electricity", height=320, margin=dict(t=20))
    st.plotly_chart(fig2, width="stretch")
    l, r = st.columns(2)
    l.markdown("**TTF seasonal strips**")
    strips = seasonal_strips(t.gas)
    l.dataframe(strips.round(2).T, width="stretch")
    r.markdown("**Formulas** (per MWh of electricity)")
    r.latex(r"CSS = P - \frac{G}{\eta_{gas}} - EUA\cdot\frac{0.202}{\eta_{gas}}")
    r.latex(r"CDS = P - \frac{C}{\eta_{coal}} - EUA\cdot\frac{0.341}{\eta_{coal}}")
    st.caption("0.202 / 0.341 tCO₂ per MWh of fuel (gas / coal); coal converted at 6.978 MWh/t and EURUSD.")

with tab2:
    c = st.columns(4)
    fair = c[0].slider("Fair Win–Sum spread (€/MWh)", 0.0, 10.0, 4.0, 0.5)
    hl = c[1].slider("Half-life (days)", 5, 80, 20)
    vol = c[2].slider("Spread vol (€/MWh, annual)", 1.0, 15.0, 6.0, 0.5)
    seed = c[3].number_input("Seed", value=3, step=1)
    c = st.columns(4)
    lookback = c[0].slider("Lookback", 10, 120, 40, 5)
    entry = c[1].slider("Entry |z|", 0.5, 3.0, 1.5, 0.1)
    lots = c[2].number_input("Lots (720 MWh each)", value=10, step=1)
    cost = c[3].slider("Cost per leg (€/MWh)", 0.0, 0.3, 0.05, 0.01)
    spread = simulate_spread_history(fair=fair, half_life=hl, vol=vol, seed=int(seed))
    df, st_ = backtest_mean_reversion(spread, lookback=lookback, entry_z=entry, lots=lots,
                                      cost_per_mwh=cost)
    m = st.columns(5)
    m[0].metric("P&L", f"€{st_['total_pnl']:,.0f}")
    m[1].metric("Sharpe", f"{st_['sharpe']:.2f}")
    m[2].metric("Max drawdown", f"€{st_['max_drawdown']:,.0f}")
    m[3].metric("Hit ratio", f"{st_['hit_ratio']:.0%} of {st_['trades']}")
    m[4].metric("Costs paid", f"€{st_['costs']:,.0f}")
    fig = go.Figure()
    fig.add_scatter(x=df.index, y=df.spread, name="Win–Sum spread")
    longs, shorts = df[df.position.diff() > 0], df[df.position.diff() < 0]
    fig.add_scatter(x=longs.index, y=longs.spread, mode="markers", name="buy",
                    marker=dict(symbol="triangle-up", size=9, color="green"))
    fig.add_scatter(x=shorts.index, y=shorts.spread, mode="markers", name="sell",
                    marker=dict(symbol="triangle-down", size=9, color="red"))
    fig.update_layout(yaxis_title="€/MWh", height=300, margin=dict(t=20))
    st.plotly_chart(fig, width="stretch")
    fig2 = go.Figure(go.Scatter(x=df.index, y=df.cum_pnl, fill="tozeroy", name="cum P&L"))
    fig2.update_layout(yaxis_title="EUR", height=260, margin=dict(t=10))
    st.plotly_chart(fig2, width="stretch")
    st.caption("Signal at t uses data up to t-1. The spread is simulated as mean-reverting by "
               "construction: the question the backtest answers is how much of that edge survives "
               "costs and parameter choices, not whether the real spread mean-reverts.")
