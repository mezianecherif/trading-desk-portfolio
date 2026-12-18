"""
KRW/USD vs Korean & US yield curves (monthly, Jan 2011 - Jan 2020, 109 obs).
Python reproduction of the R Markdown study in report/ (original: R, stargazer).

Change     KRW per USD (FRED)               Kor_*/Us_*  3m,1y,3y,5y,10y yields (Bank of Korea / FRED)
Pente_KOR  Korean slope 10y - 1y            Diffcourt   Kor_1y - Us_1y   Difflong  Kor_10y - Us_10y
Vix        CBOE VIX                         p_sc        Korean integrated-circuit export price index

Usage: python fx_analysis.py
"""
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import statsmodels.formula.api as smf

HERE = Path(__file__).parent
df = pd.read_csv(HERE / "data" / "krw_usd_rates_2011_2020.csv", parse_dates=["Date"])
(HERE / "output").mkdir(exist_ok=True)


def show(models: dict) -> None:
    rows = []
    for name, m in models.items():
        row = {"model": name, "R2": m.rsquared, "resid s.e.": m.mse_resid ** 0.5}
        for k, v in m.params.items():
            if k != "Intercept":
                row[k] = f"{v:.3f} (t={m.tvalues[k]:.1f})"
        rows.append(row)
    print(pd.DataFrame(rows).round(3).fillna("").to_string(index=False), "\n")


print("Correlation of KRW/USD with yields")
print(df[["Change", "Kor_3m", "Kor_1y", "Kor_3y", "Kor_10y", "Us_3m", "Us_1y", "Us_3y", "Us_10y"]]
      .corr()["Change"].drop("Change").round(2).to_string(), "\n")

show({t: smf.ols(f"Change ~ {t}", df).fit() for t in ["Kor_3m", "Kor_1y", "Kor_3y", "Kor_5y", "Kor_10y"]})
show({"slope": smf.ols("Change ~ Pente_KOR", df).fit(),
      "short diff": smf.ols("Change ~ Diffcourt", df).fit(),
      "long diff": smf.ols("Change ~ Difflong", df).fit()})
final = {"slope+VIX+chips": smf.ols("Change ~ Pente_KOR + Vix + p_sc", df).fit(),
         "short diff+VIX+chips": smf.ols("Change ~ Diffcourt + Vix + p_sc", df).fit(),
         "long diff+VIX+chips": smf.ols("Change ~ Difflong + Vix + p_sc", df).fit()}
show(final)

best = final["short diff+VIX+chips"]
dw = ((best.resid.diff() ** 2).sum() / (best.resid ** 2).sum())
print(f"Selected model residual Durbin-Watson = {dw:.2f} -> strong residual autocorrelation; "
      "Newey-West t-stats:")
nw = smf.ols("Change ~ Diffcourt + Vix + p_sc", df).fit(cov_type="HAC", cov_kwds={"maxlags": 6})
print(nw.tvalues.round(2).to_string())

roll = {w: df["Change"].rolling(w).corr(df["Kor_10y"]) for w in (6, 12, 18)}
fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
ax[0].plot(df["Date"], df["Change"], label="observed")
ax[0].plot(df["Date"], best.fittedvalues, label="fitted (1y diff + VIX + chip prices)")
ax[0].set(title="KRW per USD", ylabel="KRW")
ax[0].legend()
for w, s in roll.items():
    ax[1].plot(df["Date"], s, label=f"{w}m", lw=1)
ax[1].axhline(0, color="black", lw=0.6)
ax[1].set(title="Rolling correlation KRW/USD vs Korean 10y")
ax[1].legend()
fig.tight_layout()
fig.savefig(HERE / "output" / "krw_usd.png", dpi=130)
