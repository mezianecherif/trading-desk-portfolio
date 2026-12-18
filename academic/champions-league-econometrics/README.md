# What wins Champions League matches? An econometric study (UCL 2024/25)

*Université Paris-Dauphine – PSL, L3 econometrics project. group project (3 students).* The Python reproduction and critical review below are my own additions.
Original work in GRETL (`gretl/`); the written reports (French) are available on request. This repo adds a **Python reproduction** (`econometrics_summary.py`) and a critical review.

**Why it matters for a desk:** the same workflow is used daily on trading and research desks to decide whether a relationship
is real before trading it: specify, test, check residual assumptions, correct. This includes the pitfalls (ordering, small samples).

## Data
36 clubs of the 2024/25 league phase: `Y` wins, `X1` goals scored, `X2` shots on target, `X3` possession (%), `X4` squad market value (€m).

## Key results (reproduced in Python)
| Step | Result |
|---|---|
| Correlations with wins | goals 0.78, shots on target 0.70, market value 0.63, possession 0.51 (all significant) |
| Y ~ X2 + X4 | shots on target significant (t = 2.86); market value not significant (t = 1.57); R² = 0.52 |
| Chow test (squad value < / ≥ €500m) | F = 1.29 < 2.92 → **no structural break**: rich and poor clubs follow the same model |
| Fisher test, add goals and possession | F = 6.07 > 3.30 → the extra variables matter |
| Selection among all 15 models (AIC/BIC) | **Y = 0.31 + 0.20·goals + 0.0012·value**, R² = 0.65, lowest AIC (113.7) |
| Heteroskedasticity | Goldfeld-Quandt 2.57 < 2.98 and White p = 0.17 → homoskedastic |
| Corrected model (report) | quasi-differences with ρ = 0.16: ΔY = 0.48 + 0.19·ΔX1 + 0.00098·ΔX4 |

Reading: **one extra goal ≈ +0.2 wins**. Squad value adds information beyond goals only at the 10% level.
Money buys goals more than it buys wins directly.

## What I would do differently (critical review)
- **Autocorrelation tests on cross-section data depend on row order.** The report found DW = 1.49 and a significant Breusch-Godfrey test. On the dataset as saved (sorted by market value), the Python reproduction gives **DW = 2.05 and BG p = 0.34: no autocorrelation**. With clubs there is no natural time order, so these tests and the Cochrane-Orcutt correction were not needed. Heteroskedasticity-robust (HC1) standard errors are the right robustness check: goals stay significant (t = 5.4).
- The estimated ρ is **−0.16**. The quasi-difference step used **+0.16**. The script prints both.
- n = 36: AIC selection plus several tests on the same small sample risks overfitting. Next time I would use leave-one-out cross-validation and a count model (Poisson/ordered logit) for a 0–8 win count.

## Run
```bash
pip install -r requirements.txt
python econometrics_summary.py | tee output_summary.txt
```
