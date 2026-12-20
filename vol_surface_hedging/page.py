"""Streamlit page: SVI vol surface, Black-Scholes greeks and Monte Carlo delta-hedging."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from vol_surface_hedging.vol import (fit_surface, greeks, hedge_summary, market_quotes, simulate_hedge,
                                     surface_grid)

st.title("Vol Surface & Delta-Hedging")
st.caption("SVI implied-vol surface fitted to noisy quotes, Black-Scholes greeks, and a Monte Carlo "
           "market maker who sells an option and delta-hedges it.")

tab1, tab2 = st.tabs(["Surface & greeks", "Delta-hedging simulator"])

with tab1:
    c = st.columns(3)
    atm = c[0].slider("ATM vol", 0.10, 0.60, 0.20, 0.01)
    skew = c[1].slider("Skew (SVI ρ)", -0.9, 0.3, -0.55, 0.05)
    noise = c[2].slider("Quote noise (vol pts)", 0.0, 1.5, 0.3, 0.1)
    sq = market_quotes(atm_vol=atm, skew=skew, noise_vol_pts=noise)
    params, fit = fit_surface(sq)
    x, y, z = surface_grid(params, sq)
    fig = go.Figure(go.Surface(x=x * 100, y=y, z=z * 100, colorscale="Viridis", showscale=False))
    fig.update_layout(scene=dict(xaxis_title="Strike (% spot)", yaxis_title="Maturity (y)",
                                 zaxis_title="Implied vol (%)"), height=520, margin=dict(t=10, b=10))
    st.plotly_chart(fig, width="stretch")

    exp = st.selectbox("Smile", sq.expiries, index=2)
    g = fit[fit.expiry == exp]
    fig2 = go.Figure()
    fig2.add_scatter(x=g.strike, y=g.mkt_vol * 100, mode="markers", name="Market quotes")
    fig2.add_scatter(x=g.strike, y=g.svi_vol * 100, name="SVI fit")
    fig2.update_layout(xaxis_title="Strike", yaxis_title="Vol (%)", height=320, margin=dict(t=20))
    st.plotly_chart(fig2, width="stretch")
    rmse = np.sqrt((g.diff_vol_pts ** 2).mean())
    st.markdown(f"Fit RMSE **{rmse:.2f} vol pts**. Black-Scholes at the SVI vol vs market price:")
    st.dataframe(g[["strike", "type", "mkt_vol", "svi_vol", "mkt_price", "model_price", "diff_price"]]
                 .assign(mkt_vol=lambda d: d.mkt_vol * 100, svi_vol=lambda d: d.svi_vol * 100)
                 .round(3), width="stretch", hide_index=True)

    st.subheader("Greeks")
    c = st.columns(4)
    S = c[0].number_input("Spot", value=100.0)
    K = c[1].number_input("Strike", value=100.0)
    T = c[2].slider("Maturity (years)", 0.02, 2.0, 0.25, 0.01)
    sig = c[3].slider("Vol", 0.05, 0.80, 0.20, 0.01)
    gc, gp = greeks(S, K, T, sig, call=True), greeks(S, K, T, sig, call=False)
    st.dataframe(pd.DataFrame({"Call": gc, "Put": gp}).T.astype(float).round(4), width="stretch")
    st.caption("Vega per 1 vol point, theta per calendar day.")

with tab2:
    c = st.columns(4)
    sig_imp = c[0].slider("Vol sold (implied)", 0.05, 0.60, 0.20, 0.01)
    sig_real = c[1].slider("Realised vol", 0.05, 0.60, 0.20, 0.01)
    maturity_d = c[2].slider("Maturity (business days)", 5, 126, 21)
    moneyness = c[3].slider("Strike (% spot)", 80, 120, 100)
    c = st.columns(4)
    contracts = c[0].number_input("Options sold", value=1000, step=100)
    cost_bp = c[1].slider("Cost (bp of hedge traded)", 0.0, 10.0, 1.0, 0.5)
    slip_bp = c[2].slider("Slippage (bp)", 0.0, 10.0, 0.5, 0.5)
    n_paths = c[3].select_slider("Paths", [500, 1000, 2000, 4000], value=2000)

    @st.cache_data
    def run(freq, *a):
        r = simulate_hedge(freq=freq, **dict(zip(
            ["sigma_imp", "sigma_real", "T", "K", "contracts", "cost_bp", "slippage_bp", "n_paths"], a)))
        return r

    args = (sig_imp, sig_real, maturity_d / 252, float(moneyness), float(contracts), cost_bp, slip_bp, n_paths)
    res = {f: run(f, *args) for f in ("hourly", "daily", "weekly")}
    summ = pd.DataFrame({f: hedge_summary(r) for f, r in res.items()}).T
    summ.columns = ["Mean P&L", "Std P&L", "5% worst", "Theta earned", "Gamma paid", "Costs",
                    "Discretisation", "Rebalances"]
    st.dataframe(summ.round(1), width="stretch")

    fig = go.Figure()
    for f, r in res.items():
        fig.add_histogram(x=r["total"], name=f, opacity=0.6, nbinsx=60)
    fig.update_layout(barmode="overlay", xaxis_title="Hedged P&L at expiry", height=340, margin=dict(t=20))
    st.plotly_chart(fig, width="stretch")

    fig2 = go.Figure()
    for comp, colr in (("Theta earned", "#2e7d32"), ("Gamma paid", "#c62828"), ("Costs", "#757575")):
        sign = -1 if comp == "Costs" else 1
        fig2.add_bar(x=summ.index, y=sign * summ[comp], name=comp, marker_color=colr)
    fig2.add_scatter(x=summ.index, y=summ["Mean P&L"], mode="markers", marker=dict(size=12, color="black"),
                     name="Mean total")
    fig2.update_layout(barmode="relative", yaxis_title="Average P&L", height=320, margin=dict(t=20))
    st.plotly_chart(fig2, width="stretch")
    vega_pnl = res["daily"]["vega_pnl_expected"]
    st.markdown(
        f"Sold at **{sig_imp:.0%}**, realised **{sig_real:.0%}**: expected edge ≈ vega × vol gap = "
        f"**{vega_pnl:,.0f}**. More frequent hedging does not change that mean; it shrinks the "
        "dispersion (std) and raises costs. That trade-off is the market maker's job.")
