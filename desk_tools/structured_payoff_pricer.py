"""Structured products — Autocall / Phoenix / BRC payoff, Monte Carlo price and Greeks."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from desk_tools.core.structured import Market, Note, bs_greeks, bs_price, note_greeks, payoff_at_maturity, price_note

st.title("Structured Payoff Pricer")
st.caption("Single-underlying notes under Black-Scholes dynamics, priced by Monte Carlo "
           "(antithetic paths). Greeks by bump-and-reprice with common random numbers.")

with st.sidebar:
    st.header("Market")
    sigma = st.slider("Volatility", 0.05, 0.80, 0.22, 0.01)
    r = st.slider("Rate", 0.0, 0.08, 0.03, 0.0025, format="%.4f")
    q = st.slider("Dividend yield", 0.0, 0.08, 0.02, 0.0025, format="%.4f")
    n_paths = st.select_slider("MC paths", [10_000, 20_000, 40_000, 80_000], value=20_000)

kind = st.radio("Product", ["Autocall", "Phoenix", "BRC"], horizontal=True,
                captions=["Athena snowball", "Conditional coupons", "Barrier Reverse Convertible"])
c1, c2, c3 = st.columns(3)
maturity = c1.slider("Maturity (years)", 1.0, 8.0, 3.0, 0.5)
freq = c2.selectbox("Observations / year", [1, 2, 4, 12], index=0 if kind != "Phoenix" else 2)
coupon = c3.slider("Coupon p.a.", 0.0, 0.25, 0.08, 0.005, format="%.3f")
d1, d2, d3 = st.columns(3)
autocall = d1.slider("Autocall level", 0.80, 1.20, 1.00, 0.01, disabled=kind == "BRC")
cpn_barrier = d2.slider("Coupon barrier", 0.40, 1.00, 0.70, 0.01, disabled=kind != "Phoenix")
cap_barrier = d3.slider("Capital barrier", 0.30, 1.00, 0.60, 0.01)
memory = st.checkbox("Memory coupon (Phoenix)", True, disabled=kind != "Phoenix")
american = st.checkbox("Continuous barrier monitoring (BRC)", False, disabled=kind != "BRC")

note = Note(kind=kind, maturity=maturity, obs_per_year=freq, coupon=coupon, autocall_level=autocall,
            coupon_barrier=cpn_barrier, capital_barrier=cap_barrier, memory=memory,
            american_barrier=american)
mkt = Market(sigma=sigma, r=r, q=q)

with st.spinner("Pricing…"):
    res = price_note(note, mkt, n_paths=n_paths)
    g = note_greeks(note, mkt, n_paths=n_paths)

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Fair value", f"{res['price']:.2f}%", help=f"MC std error ±{res['std_err']:.2f}")
m2.metric("Issuer margin vs 100", f"{100 - res['price']:+.2f}%")
m3.metric("Delta (per +1% spot)", f"{g['delta_1pct']:+.3f}")
m4.metric("Gamma (per 1%)", f"{g['gamma_1pct']:+.3f}")
m5.metric("Vega (per vol pt)", f"{g['vega_1vol']:+.3f}")
st.caption(f"Probability of capital loss at maturity: {res['prob_capital_loss']:.1%}")

left, right = st.columns(2)
with left:
    st.subheader("Redemption at maturity")
    grid = np.linspace(0.2, 1.6, 281)
    pay = payoff_at_maturity(note, grid)
    fig = go.Figure(go.Scatter(x=grid * 100, y=pay, mode="lines", name="Note"))
    fig.add_scatter(x=grid * 100, y=grid * 100, mode="lines", line_dash="dot", name="Underlying")
    fig.add_vline(x=cap_barrier * 100, line_dash="dash", annotation_text="Capital barrier")
    fig.update_layout(xaxis_title="Final level (% of initial)", yaxis_title="Redemption (% notional)",
                      height=360, margin=dict(t=20))
    st.plotly_chart(fig, width="stretch")
with right:
    st.subheader("Early redemption probabilities")
    if res["autocall_prob"]:
        fig2 = go.Figure(go.Bar(x=[f"{t:.2f}y" for t in res["obs_times"]], y=res["autocall_prob"]))
        fig2.update_layout(yaxis_tickformat=".0%", height=360, margin=dict(t=20))
        st.plotly_chart(fig2, width="stretch")
    else:
        st.info("A BRC has no autocall: it always runs to maturity.")

with st.expander("Building block: the embedded down-and-in put"):
    k = st.slider("Strike (% of spot)", 50, 120, 100)
    vp = bs_price(100, k, maturity, r, q, sigma, "put")
    gk = bs_greeks(100, k, maturity, r, q, sigma, "put")
    st.write(f"Vanilla put {k}% · {maturity:.1f}y: **{vp:.2f}** | delta {gk['delta']:+.3f} | "
             f"gamma {gk['gamma']:.4f} | vega {gk['vega']:.3f}")
    st.caption("The investor is short this put (made path-dependent by the barrier): selling "
               "downside volatility funds the coupon. That is why these notes have negative vega.")
