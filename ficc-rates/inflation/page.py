"""Streamlit page: EUR inflation breakevens, linkers (A) vs inflation swaps (B)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inflation as inf  # noqa: E402

st.title("EUR Inflation: Linker Breakevens vs Inflation Swaps")
st.warning("**Illustrative rates.** Nominal, real and swap rates are illustrative or simulated, not market "
           "data. Only the HICPxT history (Eurostat, euro area, overall index excluding tobacco) is real.")
st.caption("Two routes to the market's inflation expectation: real vs nominal bond yields (approach A), and "
           "zero-coupon / year-on-year inflation swaps with HICPxT seasonality and a 3-month lag (approach B).")

PILLARS = np.array([1, 2, 3, 5, 7, 10, 15, 20, 30], float)


@st.cache_data(ttl=24 * 3600, show_spinner="Downloading HICPxT from Eurostat…")
def hicp_data() -> tuple[pd.Series, str]:
    return inf.fetch_hicp()


@st.cache_data
def nominal_df(t: tuple[float, ...]) -> np.ndarray:
    return inf.nominal_discount_factors(np.array(t))


def quotes_editor(label: str, default: dict, key: str) -> dict[float, float]:
    """Editable pillar table -> {maturity: rate %}."""
    df = pd.DataFrame({"maturity_y": list(default), "rate_%": list(default.values())})
    edited = st.data_editor(df, key=key, width="stretch", num_rows="fixed",
                            column_config={"rate_%": st.column_config.NumberColumn(label, format="%.2f")})
    return {float(m): float(r) for m, r in zip(edited["maturity_y"], edited["rate_%"])}


hicp, source = hicp_data()
with st.sidebar:
    st.header("Inputs (illustrative)")
    st.caption("Real zero rates (approach A)")
    real_q = quotes_editor("real zero %", inf.REAL_ZERO_DEFAULT, "real")
    st.caption("Zero-coupon inflation swap quotes (approach B)")
    zc_q = quotes_editor("ZCIS %", inf.ZCIS_DEFAULT, "zcis")
    years_season = st.slider("Seasonality: years of history", 3, 20, 10)
    lag = st.number_input("Indexation lag (months)", 0, 6, 3)

# --------------------------------------------------------------------------- approach A
st.subheader("A · Breakeven from linkers")
df_p = nominal_df(tuple(PILLARS))
nom = inf.zero_from_df(df_p, PILLARS)
real = inf.interp_zero(real_q, PILLARS)
be_a = inf.breakeven_from_bonds(nom, real)
fig = go.Figure()
fig.add_scatter(x=PILLARS, y=nom * 100, name="Nominal zero (€STR OIS bootstrap)", mode="lines+markers")
fig.add_scatter(x=PILLARS, y=real * 100, name="Real zero (illustrative)", mode="lines+markers")
fig.add_scatter(x=PILLARS, y=be_a * 100, name="Breakeven A", mode="lines+markers", line=dict(width=3))
fig.update_layout(xaxis_title="Maturity (y)", yaxis_title="%", height=380, margin=dict(t=20))
st.plotly_chart(fig, width="stretch")
st.caption("Breakeven = (1 + nominal) / (1 + real) − 1. The nominal curve is the €STR OIS curve from the "
           "swap-curve bootstrapping project; real yields are inputs in the sidebar.")

# --------------------------------------------------------------------------- approach B
st.subheader("B · Inflation swaps")
st.caption(f"HICPxT source: **{source}** · {hicp.index[0]} → {hicp.index[-1]} · "
           f"last value {hicp.iloc[-1]:.2f} (2015 = 100)")
season = inf.monthly_seasonality(hicp, years=years_season)
curve = inf.InflationCurve(base_month=hicp.index[-1], base_index=float(hicp.iloc[-1]), zc=zc_q,
                           seasonality=season, lag_months=int(lag))
c1, c2 = st.columns(2)
fig_s = go.Figure(go.Bar(x=["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
                         y=season.to_numpy() * 1e4))
fig_s.update_layout(title="Monthly seasonality (bp of m/m change)", yaxis_title="bp", height=340,
                    margin=dict(t=40))
c1.plotly_chart(fig_s, width="stretch")
fwd = curve.forward_table(years=5)
fig_f = go.Figure()
fig_f.add_scatter(x=fwd["reference_month"], y=fwd["index_flat"], name="Without seasonality")
fig_f.add_scatter(x=fwd["reference_month"], y=fwd["index_seasonal"], name="With seasonality")
fig_f.update_layout(title="Forward HICPxT (reference month)", height=340, margin=dict(t=40))
c2.plotly_chart(fig_f, width="stretch")
st.caption(f"Base month {curve.base_month}: the index fixed today. With a {lag}-month lag, a swap traded in "
           f"{curve.base_month + int(lag)} and maturing T years later references the index of "
           f"{curve.base_month} + T years.")

st.markdown("**Price a swap**")
p1, p2, p3, p4 = st.columns(4)
mat = p1.number_input("Maturity (y)", 0.5, 30.0, 5.0, 0.5)
notional = p2.number_input("Notional (EUR m)", 1.0, 1000.0, 10.0, 1.0) * 1e6
traded_zc = p3.number_input("Traded ZC fixed rate %", -2.0, 10.0, 2.10, 0.01) / 100
traded_yoy = p4.number_input("Traded YoY fixed rate %", -2.0, 10.0, 2.10, 0.01) / 100
df_t = float(nominal_df((mat,))[0])
k_zc = inf.zc_fair_rate(curve, mat)
yoy_years = max(1, int(round(mat)))
dfs = nominal_df(tuple(float(i) for i in range(1, yoy_years + 1)))
k_yoy = inf.yoy_fair_rate(curve, dfs)
m1, m2, m3, m4 = st.columns(4)
m1.metric("ZC fair rate", f"{k_zc * 100:.3f} %")
m2.metric("ZC value (receive inflation)", f"€{inf.zc_swap_value(curve, df_t, mat, traded_zc, notional):,.0f}")
m3.metric(f"YoY fair rate ({yoy_years}y)", f"{k_yoy * 100:.3f} %")
m4.metric("YoY value (receive inflation)", f"€{inf.yoy_swap_value(curve, dfs, traded_yoy, notional):,.0f}")
st.caption("Values are for the inflation receiver (pays fixed). The YoY rate uses forward YoY ratios "
           "without convexity adjustment, so it is a slight approximation.")

# --------------------------------------------------------------------------- A vs B
st.subheader("A vs B · Swap breakeven minus linker breakeven")
be_b = np.array([inf.zc_fair_rate(curve, t) for t in PILLARS])
gap_bp = (be_b - be_a) * 1e4
table = pd.DataFrame({"maturity_y": PILLARS, "breakeven_A_%": be_a * 100, "breakeven_B_%": be_b * 100,
                      "B − A (bp)": gap_bp})
cA, cB = st.columns([1, 1])
cA.dataframe(table.style.format({"maturity_y": "{:.0f}", "breakeven_A_%": "{:.3f}", "breakeven_B_%": "{:.3f}",
                                 "B − A (bp)": "{:+.1f}"}), width="stretch", hide_index=True)
fig_g = go.Figure(go.Bar(x=PILLARS, y=gap_bp))
fig_g.update_layout(xaxis_title="Maturity (y)", yaxis_title="bp", height=320, margin=dict(t=20))
cB.plotly_chart(fig_g, width="stretch")
st.info("**What the gap means.** In practice swap breakevens usually sit above linker breakevens. The gap "
        "mixes several things: the liquidity and funding (repo) premium of linkers, demand from inflation "
        "payers (pension funds hedging liabilities), the asset-swap spread between government bonds and €STR "
        "(here the nominal curve is OIS but real yields are a bond curve), and convention differences (lag "
        "interpolation, seasonality, fixing month). With illustrative inputs the size of the gap is not "
        "informative: only the method is.")

# --------------------------------------------------------------------------- CPI scenario
st.subheader("CPI print scenario")
s1, s2, s3 = st.columns(3)
surprise = s1.slider("Surprise vs consensus (bp of m/m)", -30, 30, 10)
persist = s2.slider("Share passed to the forward curve", 0.0, 1.0, 1.0, 0.1,
                    help="1 = the higher index level stays in every future fixing; 0 = it reverses before maturity.")
s_mat = s3.number_input("Swap maturity (y)", 0.5, 30.0, 5.0, 0.5, key="scen_mat")
s_df = float(nominal_df((s_mat,))[0])
pnl = inf.cpi_surprise_pnl(curve, s_df, s_mat, notional, surprise, persist)
st.metric(f"P&L on €{notional / 1e6:,.0f}m ZC swap, inflation receiver, base already fixed", f"€{pnl:,.0f}")
st.caption("dV = N × DF(T) × I(T)/I(base) × persistence × surprise. A seasoned swap gains because its base "
           "index is fixed while the index it will receive moves up. A new swap whose base is the surprise "
           "month would barely move.")
