# Financial Development Index: PCA + Varimax (R)

*Université Paris-Dauphine – PSL, "Initiation à R pour l'Économie". group project (2 students).* The cleaned rewrite `pca_index.R` is my own work.
Original report (French) available on request. `pca_index.R` is a **cleaned and corrected rewrite** of the course script.

## EN – What it does
Builds an IMF-style **Financial Development Index** with two pillars, each made of three sub-indicators:

| Institutions | Markets |
|---|---|
| ID depth (private credit, fund, pension and insurance assets / GDP) | MD depth (stock-market cap, traded value, debt securities / GDP) |
| IA access (bank branches, ATMs per 100k adults) | MA access (market cap outside the top 10, non-financial corporate bonds) |
| IE efficiency (net interest margin, cost ratios, ROA, ROE) | ME efficiency (stock-market turnover) |

**Pipeline**
1. **Imputation** by country mean (generalises the original Chile-only fix).
2. **IQR outliers** (1.5 × IQR) are reported, then winsorised.
3. **Min-Max and Z-score** normalisation.
4. **PCA per sub-indicator** (FactoMineR). Factors are retained by Kaiser > 1 and > 10% of variance, stopping at 70% cumulative. Then a **Varimax rotation**.
5. **OECD/JRC weights**: squared rotated loadings, scaled per factor, weighted by explained variance.
6. **Additive vs geometric** aggregation into the two pillars. Geometric aggregation penalises imbalance: a country cannot offset weak access with deep markets.
7. Yearly averages and charts. On the course data both pillars peak around **2007–08** and then fall, with markets more volatile than institutions.

**Fixes vs the original script**
- Duplicate function definitions removed (`min_max` ×3, `maximum`/`minimum`/`stats_descri` ×2, `rotation_acp` ×2).
- The first `min_max` divided by `max − x`.
- `geometric_index` used `n <- length` (the function itself).
- The factor-selection rule returned 0 when PC1 explained > 70%.
- The Varimax rotation was computed but never used in the weights.
- Negative PCA scores were replaced by 1e-6 before the geometric mean, which collapsed the index towards 0. Sub-indices are now rescaled to [1, 100] first.
- `install.packages` calls were scattered through the script, and `corrplot()` was called on an undefined object.
- The script now runs end to end with `Rscript`. If the course file is absent it generates a synthetic panel with the same structure; the original dataset is not redistributed.

## FR – En bref
Construction d'un indice composite de développement financier (institutions vs marchés) :
- détection des valeurs aberrantes par IQR, imputation, normalisation Min-Max / Z-score ;
- ACP par sous-indicateur avec rotation Varimax (FactoMineR, factoextra) et pondération OCDE ;
- comparaison des agrégations additive et géométrique.

Le script a été nettoyé : doublons supprimés, faute de frappe `length` corrigée, critère de sélection des facteurs et agrégation géométrique corrigés.

## Run
```r
# R >= 4.2
install.packages(c("FactoMineR", "factoextra", "corrplot"))
# optional: put the course file in data/data_base.csv (sep ";")
Rscript pca_index.R
```
Outputs (`output/`, committed here from the synthetic panel, so the numbers are illustrative): descriptive stats, PCA weights, scree plots, correlation matrices, indices by country-year, and `indices_by_year.png`.
