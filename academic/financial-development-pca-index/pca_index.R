# =============================================================================
# Financial Development Index: PCA with Varimax rotation  (cleaned version)
# Université Paris-Dauphine, "Initiation à R pour l'Économie"
# Group project (2 students). Cleaned and corrected rewrite: Méziane Cherif
#
# Builds two composite indices (financial INSTITUTIONS, financial MARKETS) from
# 6 sub-indicators, following the IMF Financial Development Index structure:
#   ID  institutions depth       (ID1..ID4)   MD  markets depth      (MD1..MD5)
#   IA  institutions access      (IA1, IA2)   MA  markets access     (MA1, MA2)
#   IE  institutions efficiency  (IE1..IE5)   ME  markets efficiency (ME1)
#
# Pipeline: impute -> IQR outlier report -> winsorise -> normalise (min-max / z-score)
#           -> PCA per sub-indicator -> Varimax -> OECD weights -> sub-indices
#           -> additive vs geometric aggregation -> yearly averages and charts.
#
# Input : data/data_base.csv (sep ";", columns Country, ISO, Year, ID1..ME1).
#         The original course file is not redistributed; if it is absent a
#         synthetic panel with the same structure is generated so the script runs.
# Run   : Rscript pca_index.R        (outputs written to output/)
# =============================================================================

suppressPackageStartupMessages({
  library(FactoMineR)   # PCA
  library(factoextra)   # scree plots, correlation circles
  library(corrplot)
})

set.seed(2025)
dir.create("output", showWarnings = FALSE)

SUB_INDICATORS <- list(
  ID = paste0("ID", 1:4), IA = paste0("IA", 1:2), IE = paste0("IE", 1:5),
  MD = paste0("MD", 1:5), MA = paste0("MA", 1:2), ME = "ME1"
)
PILLARS <- list(Institutions = c("ID", "IA", "IE"), Markets = c("MD", "MA", "ME"))

# ----------------------------------------------------------------------------- 1. utilities
# (each defined once; the original script redefined several of them up to 3 times)

stats_descri <- function(x) {
  data.frame(Min = min(x, na.rm = TRUE), Q1 = quantile(x, 0.25, na.rm = TRUE, names = FALSE),
             Median = median(x, na.rm = TRUE), Mean = mean(x, na.rm = TRUE),
             Q3 = quantile(x, 0.75, na.rm = TRUE, names = FALSE), Max = max(x, na.rm = TRUE),
             NAs = sum(is.na(x)))
}

min_max <- function(x) {                       # fixed: original divided by (max - x)
  r <- range(x, na.rm = TRUE)
  if (diff(r) == 0) return(rep(0, length(x)))
  (x - r[1]) / diff(r)
}

z_score <- function(x) {
  s <- sd(x, na.rm = TRUE)
  if (s == 0) return(rep(0, length(x)))
  (x - mean(x, na.rm = TRUE)) / s
}

iqr_bounds <- function(x, k = 1.5) {
  q <- quantile(x, c(0.25, 0.75), na.rm = TRUE, names = FALSE)
  c(lower = q[1] - k * diff(q), upper = q[2] + k * diff(q))
}

winsorise <- function(x, k = 1.5) {
  b <- iqr_bounds(x, k)
  pmin(pmax(x, b["lower"]), b["upper"])
}

aggreg_additive <- function(mat, w = rep(1 / ncol(mat), ncol(mat))) {
  stopifnot(is.matrix(mat), length(w) == ncol(mat))
  as.vector(mat %*% w)
}

geometric_index <- function(mat) {
  # fixed: original used `n <- length` (the function, not length(mat)) and took the
  # product of the whole matrix. Here: row-wise geometric mean of strictly positive inputs.
  stopifnot(is.matrix(mat), all(mat > 0, na.rm = TRUE))
  exp(rowMeans(log(mat), na.rm = TRUE))
}

# ----------------------------------------------------------------------------- 2. data
load_data <- function(path = "data/data_base.csv") {
  if (file.exists(path)) {
    return(read.csv(path, sep = ";", header = TRUE))
  }
  message("data/data_base.csv not found: generating a synthetic panel (30 countries x 2004-2015).")
  grid <- expand.grid(Country = sprintf("Country_%02d", 1:30), Year = 2004:2015,
                      stringsAsFactors = FALSE)
  grid$ISO <- toupper(substr(gsub("Country_", "C", grid$Country), 1, 3))
  lvl  <- rnorm(30, 0, 1)[as.integer(factor(grid$Country))]          # country fixed effect
  cyc  <- ifelse(grid$Year <= 2007, (grid$Year - 2004) * 0.25, 0.75 - (grid$Year - 2007) * 0.12)
  mcyc <- ifelse(grid$Year <= 2007, (grid$Year - 2004) * 0.45, 1.35 - (grid$Year - 2007) * 0.30)
  for (s in names(SUB_INDICATORS)) {
    f <- rnorm(nrow(grid))                                            # sub-indicator factor
    trend <- if (s %in% PILLARS$Markets) mcyc else cyc
    for (v in SUB_INDICATORS[[s]]) {
      grid[[v]] <- 50 + 15 * (0.6 * lvl + 0.5 * f + 0.4 * trend) + rnorm(nrow(grid), 0, 6)
    }
  }
  grid$ID1[sample(which(grid$Country == "Country_07"), 3)] <- NA     # missing values to impute
  grid$MD2[sample(nrow(grid), 4)] <- grid$MD2[sample(nrow(grid), 4)] * 4   # outliers
  grid[, c("Country", "ISO", "Year", unlist(SUB_INDICATORS))]
}

impute_country_mean <- function(df, vars) {
  # generalises the original Chile-only (ISO == "CHL") imputation of ID1 to every country / variable
  for (v in vars) {
    m <- ave(df[[v]], df$Country, FUN = function(x) mean(x, na.rm = TRUE))
    df[[v]] <- ifelse(is.na(df[[v]]), m, df[[v]])
    df[[v]][is.na(df[[v]])] <- median(df[[v]], na.rm = TRUE)          # country with no data at all
  }
  df
}

# ----------------------------------------------------------------------------- 3. PCA + Varimax per sub-indicator
n_factors <- function(eig) {
  # Kaiser (eigenvalue > 1), each factor > 10% of variance, stop once cumulative >= 70%.
  # fixed: the original `cumsum(...) <= 70` returned 0 when the first factor alone explained > 70%.
  keep <- 0
  for (i in seq_len(nrow(eig))) {
    if (eig[i, 1] <= 1 || eig[i, 2] <= 10) break
    keep <- i
    if (eig[i, 3] >= 70) break
  }
  max(1, keep)
}

sub_index <- function(X, name) {
  if (ncol(X) == 1) {                                  # ME: single variable, no PCA needed
    return(list(score = as.vector(scale(X)), weights = setNames(1, colnames(X)), n_fac = 1))
  }
  pca <- PCA(X, scale.unit = TRUE, ncp = ncol(X), graph = FALSE)
  eig <- get_eigenvalue(pca)
  k <- n_factors(eig)
  L <- pca$var$coord[, 1:k, drop = FALSE]
  if (k > 1) L <- unclass(varimax(L)$loadings)         # rotation actually used below (it was computed but ignored before)
  # OECD/JRC Handbook weighting: squared rotated loadings scaled to unity sum per factor,
  # each variable takes its largest one, factors weighted by explained variance.
  sq <- sweep(L^2, 2, colSums(L^2), "/")
  fac_w <- eig[1:k, 1] / sum(eig[1:k, 1])
  w <- apply(sq, 1, max) * fac_w[apply(sq, 1, which.max)]
  w <- w / sum(w)
  png(file.path("output", paste0("scree_", name, ".png")), width = 700, height = 450)
  print(fviz_eig(pca, addlabels = TRUE, barfill = "steelblue") + ggplot2::labs(title = paste("Scree plot -", name)))
  dev.off()
  list(score = as.vector(scale(X) %*% w), weights = w, n_fac = k,
       var_explained = eig[k, 3])
}

# ----------------------------------------------------------------------------- 4. main
df <- load_data()
vars <- unlist(SUB_INDICATORS)
cat("Countries:", length(unique(df$Country)), "| years:", paste(range(df$Year), collapse = "-"), "\n")

desc <- do.call(rbind, lapply(df[vars], stats_descri))
write.csv(round(desc, 3), "output/descriptive_stats.csv")

df <- impute_country_mean(df, vars)
outliers <- sapply(df[vars], function(x) { b <- iqr_bounds(x); sum(x < b[1] | x > b[2]) })
cat("IQR outliers per variable (winsorised before PCA):\n"); print(outliers[outliers > 0])
df[vars] <- lapply(df[vars], winsorise)

# correlation within each sub-indicator: PCA only makes sense if variables co-move
png("output/correlations.png", width = 1200, height = 800); par(mfrow = c(2, 3))
for (s in names(SUB_INDICATORS)) if (length(SUB_INDICATORS[[s]]) > 1)
  corrplot(cor(df[SUB_INDICATORS[[s]]]), method = "color", addCoef.col = "white", title = s, mar = c(0, 0, 2, 0))
dev.off()

subs <- lapply(names(SUB_INDICATORS), function(s) sub_index(as.matrix(df[SUB_INDICATORS[[s]]]), s))
names(subs) <- names(SUB_INDICATORS)
weights <- do.call(rbind, lapply(names(subs), function(s)
  data.frame(sub_indicator = s, variable = names(subs[[s]]$weights), weight = round(subs[[s]]$weights, 3),
             factors_kept = subs[[s]]$n_fac)))
print(weights)
write.csv(weights, "output/pca_weights.csv", row.names = FALSE)

# sub-indices rescaled to [1, 100] so the geometric mean is defined
# (the original replaced negative PCA scores by 1e-6, which collapsed the geometric index towards 0)
S <- sapply(subs, function(x) 1 + 99 * min_max(x$score))
final <- data.frame(Country = df$Country, Year = df$Year)
for (p in names(PILLARS)) {
  M <- S[, PILLARS[[p]], drop = FALSE]
  final[[paste0(p, "_Additive")]]  <- aggreg_additive(M)
  final[[paste0(p, "_Geometric")]] <- geometric_index(M)
}
write.csv(final, "output/indices_by_country_year.csv", row.names = FALSE)

yearly <- aggregate(. ~ Year, data = final[, -1], FUN = mean)
print(round(yearly, 2))
png("output/indices_by_year.png", width = 1100, height = 450); par(mfrow = c(1, 2))
for (m in c("Additive", "Geometric")) {
  y <- yearly[, paste0(c("Institutions_", "Markets_"), m)]
  matplot(yearly$Year, y, type = "l", lwd = 2, lty = 1, col = c("steelblue", "orange"),
          xlab = "Year", ylab = paste(m, "index (1-100)"), main = paste(m, "aggregation"))
  abline(v = 2008, lty = 2, col = "grey"); grid()
  legend("topright", c("Institutions", "Markets"), col = c("steelblue", "orange"), lwd = 2)
}
dev.off()
cat("Done. Outputs in output/\n")
