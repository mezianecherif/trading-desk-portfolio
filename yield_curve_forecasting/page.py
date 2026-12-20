"""Streamlit page: EUR curve — Nelson-Siegel / Svensson, PCA, forecast, relative value."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from yield_curve_forecasting.curve import (LABELS, TENORS, backtest_rv, carry_roll_bp, dl_backtest,
                                           dl_forecast, fit_ns, fit_svensson, nelson_siegel, pca,
                                           simulate_history, svensson)

st.title("Yield Curve: Nelson-Siegel, PCA & Relative Value")
st.caption("Simulated EUR curve (3M–30Y, 3 years of daily data). Fit, decompose, forecast, then "
           "trade the shape with DV01-neutral steepeners and butterflies.")


@st.cache_data
def history(seed: int, noise: float) -> pd.DataFrame:
    return simulate_history(seed=seed, noise_bp=noise)


with st.sidebar:
    st.header("Data")
    seed = st.number_input("Simulation seed", value=21, step=1)
    noise = st.slider("Pricing noise (bp)", 0.0, 4.0, 1.5, 0.25)
curves = history(int(seed), noise)
dates = curves.index
day = st.select_slider("Curve date", options=list(dates.strftime("%Y-%m-%d")),
                       value=dates[-1].strftime("%Y-%m-%d"))
today = curves.loc[day]

tab1, tab2, tab3, tab4 = st.tabs(["Curve fit", "PCA", "Forecast", "Relative value"])

with tab1:
    ns, sv = fit_ns(TENORS, today.values), fit_svensson(TENORS, today.values)
    t = np.linspace(0.25, 30, 200)
    fig = go.Figure()
    fig.add_scatter(x=TENORS, y=today.values, mode="markers", name="Market", marker=dict(size=9))
    fig.add_scatter(x=t, y=nelson_siegel(t, *ns.params.values()), name=f"Nelson-Siegel ({ns.rmse_bp:.2f} bp)")
    fig.add_scatter(x=t, y=svensson(t, *sv.params.values()), name=f"Svensson ({sv.rmse_bp:.2f} bp)",
                    line=dict(dash="dash"))
    fig.update_layout(xaxis_title="Maturity (years)", yaxis_title="Yield (%)", height=420, margin=dict(t=20))
    st.plotly_chart(fig, width="stretch")
    c1, c2 = st.columns(2)
    c1.markdown("**Nelson-Siegel**")
    c1.dataframe(pd.Series(ns.params).round(4).to_frame("value"), width="stretch")
    c2.markdown("**Svensson**")
    c2.dataframe(pd.Series(sv.params).round(4).to_frame("value"), width="stretch")
    st.caption("β0 = long-run level, β1 = short minus long (slope), β2 = hump (curvature), τ = where it peaks.")

with tab2:
    load, ev, scores = pca(curves)
    c1, c2 = st.columns([2, 1])
    fig = go.Figure()
    for col in load:
        fig.add_scatter(x=LABELS, y=load[col], mode="lines+markers", name=col)
    fig.update_layout(yaxis_title="Loading", height=380, margin=dict(t=20))
    c1.plotly_chart(fig, width="stretch")
    fig2 = go.Figure(go.Bar(x=ev.index, y=ev.values * 100, text=[f"{v:.1%}" for v in ev], textposition="outside"))
    fig2.update_layout(yaxis_title="Variance explained (%)", height=380, margin=dict(t=20))
    c2.plotly_chart(fig2, width="stretch")
    st.markdown(f"Three factors explain **{ev.sum():.1%}** of daily curve moves "
                f"(level {ev.iloc[0]:.0%}, slope {ev.iloc[1]:.0%}, curvature {ev.iloc[2]:.1%}). "
                "Hedge PC1 with DV01, PC2 with a curve trade, PC3 with a fly.")

with tab3:
    h = st.slider("Forecast horizon (business days)", 5, 63, 21)
    hist = curves.loc[:day]
    fc = dl_forecast(hist, h)
    fig = go.Figure()
    fig.add_scatter(x=TENORS, y=today.values, mode="lines+markers", name=f"Today ({day})")
    fig.add_scatter(x=TENORS, y=fc.values, mode="lines+markers", name=f"Diebold-Li in {h}d",
                    line=dict(dash="dash"))
    fig.update_layout(xaxis_title="Maturity (years)", yaxis_title="Yield (%)", height=380, margin=dict(t=20))
    st.plotly_chart(fig, width="stretch")
    if len(hist) > 2 * 252 + h + 20:
        bt = dl_backtest(hist, h)
        comp = pd.DataFrame({"Diebold-Li": bt["diebold_li"], "Random walk": bt["random_walk"]}).round(1)
        st.markdown(f"**Out-of-sample RMSE (bp), {bt['n']} forecast dates**")
        st.dataframe(comp.T, width="stretch")
        st.caption("Beating the random walk on rates is hard: if Diebold-Li does not win here, that "
                   "is the honest result, and why desks use factor models for risk more than for direction.")
    else:
        st.info("Pick a later date to get an out-of-sample backtest (needs 2 years of history).")

with tab4:
    c1, c2, c3, c4 = st.columns(4)
    trade = c1.radio("Trade", ["steepener", "butterfly"],
                     format_func=lambda x: {"steepener": "2s10s steepener", "butterfly": "2s5s10s fly"}[x])
    dv01 = c2.number_input("DV01 per leg (EUR/bp)", value=10_000, step=1_000)
    lookback = c3.slider("Z-score lookback (days)", 20, 120, 60, 5)
    entry = c4.slider("Entry |z|", 0.5, 2.5, 1.0, 0.1)
    cost = st.slider("Transaction cost (bp of DV01 per switch)", 0.0, 1.0, 0.25, 0.05)
    df, stats = backtest_rv(curves, trade, dv01=dv01, lookback=lookback, entry_z=entry, cost_bp=cost)
    m = st.columns(5)
    m[0].metric("Total P&L", f"€{stats['total_pnl']:,.0f}")
    m[1].metric("Sharpe", f"{stats['sharpe']:.2f}")
    m[2].metric("Max drawdown", f"€{stats['max_drawdown']:,.0f}")
    m[3].metric("Trades", stats["trades"])
    m[4].metric("Hit ratio (days)", f"{stats['hit_ratio_days']:.0%}")
    fig = go.Figure()
    fig.add_scatter(x=df.index, y=df.cum_pnl, name="Cumulative P&L")
    fig.add_scatter(x=df.index, y=df.pnl_carry_roll.cumsum(), name="of which carry & roll",
                    line=dict(dash="dot"))
    fig.update_layout(yaxis_title="EUR", height=360, margin=dict(t=20))
    st.plotly_chart(fig, width="stretch")
    fig2 = go.Figure(go.Scatter(x=df.index, y=df.spread_bp, name="spread (bp)"))
    fig2.update_layout(yaxis_title="2s10s (bp)" if trade == "steepener" else "2×5Y − 2Y − 10Y (bp)",
                       height=250, margin=dict(t=10))
    st.plotly_chart(fig2, width="stretch")
    st.markdown("**Carry & roll-down on the selected date** (bp of yield, 3-month horizon, 3M funding)")
    st.dataframe(pd.DataFrame([carry_roll_bp(today, t) for t in ("2Y", "5Y", "10Y", "30Y")])
                 .set_index("tenor").round(2), width="stretch")
