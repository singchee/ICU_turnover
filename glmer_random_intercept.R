# Sensitivity analysis for notebook 4: the ICU unit as a random intercept, (1 | unit), fitted by lme4::glmer,
# as in the ANZICS SES and post-COVID mortality papers. The main analysis (notebook 4) has the unit as a fixed effect.
# Called from notebook 4 with Rscript; writes aggregate tables only (no unit-level estimates: ranef() is never saved).
#
# Usage: Rscript glmer_random_intercept.R <efficiency_cohort.parquet> <output folder> <settings JSON file>
# (a file, not a JSON string: Rscript on Windows breaks arguments that contain double quotes)
# Settings: ralos_cuts (finite cut-points; Inf is added here), ralos_labels, ralos_reference, nagq, small_cell

suppressPackageStartupMessages({
  library(lme4)
  library(arrow)
  library(jsonlite)
})
cat(R.version.string, "| lme4", as.character(packageVersion("lme4")), "| arrow", as.character(packageVersion("arrow")), "\n")

args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 3) stop("expected 3 arguments: cohort file, output folder, settings JSON file")
cohort_file <- args[1]
out_dir <- args[2]
s <- fromJSON(args[3])  # fromJSON reads a file path as well as a string

# cohort and exposure, cut exactly as in notebook 4 (left-closed bands)
d <- as.data.frame(read_parquet(cohort_file, col_select = c("DSITEID", "IcuAdmitYYYY", "CARETYPE", "RALOS", "anzrod_logit",
                                                            "post_icu_death", "icu_readmission")))
d$ralos_band <- relevel(cut(d$RALOS, c(s$ralos_cuts, Inf), labels = s$ralos_labels, right = FALSE), ref = s$ralos_reference)
d$caretype <- factor(ifelse(is.na(d$CARETYPE), "missing", as.character(as.integer(d$CARETYPE))))
d$year <- factor(d$IcuAdmitYYYY)
d$unit <- factor(d$DSITEID)
cat("Rows:", nrow(d), "| units:", nlevels(d$unit), "\n")
cat("RALOS band blank (should be 0):", sum(is.na(d$ralos_band)), "\n")
if (anyNA(d$ralos_band)) stop("RALOS band check failed")

suppress <- function(n) ifelse(n > 0 & n < s$small_cell, paste0("<", s$small_cell), format(n, scientific = FALSE, trim = TRUE))

odds_ratios <- list()
info <- list()
for (outcome in c("post_icu_death", "icu_readmission")) {
  started <- Sys.time()
  model <- glmer(as.formula(paste(outcome, "~ ralos_band + anzrod_logit + caretype + year + (1 | unit)")),
                 data = d, family = binomial, nAGQ = s$nagq,
                 control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 1e5)))
  minutes <- round(as.numeric(difftime(Sys.time(), started, units = "mins")), 1)

  # exposure and severity terms only; Wald 95% CI from the model covariance
  b <- fixef(model)
  se <- sqrt(diag(as.matrix(vcov(model))))
  terms <- c(grep("^ralos_band", names(b), value = TRUE), "anzrod_logit")
  odds_ratios[[outcome]] <- data.frame(
    term = sub("^ralos_band", "ralos_band=", terms),
    odds_ratio = round(exp(b[terms]), 3),
    ci_low = round(exp(b[terms] - 1.959964 * se[terms]), 3),
    ci_high = round(exp(b[terms] + 1.959964 * se[terms]), 3),
    p_value = round(2 * pnorm(-abs(b[terms] / se[terms])), 4),
    outcome = outcome)

  # between-unit variation: variance of the random intercept and the median odds ratio (Merlo 2006)
  unit_variance <- as.numeric(VarCorr(model)$unit)
  messages <- model@optinfo$conv$lme4$messages
  info[[outcome]] <- data.frame(
    outcome = outcome, n = suppress(nrow(d)), events = suppress(sum(d[[outcome]])), units = nlevels(d$unit),
    unit_variance = round(unit_variance, 4), median_odds_ratio = round(exp(sqrt(2 * unit_variance) * qnorm(0.75)), 3),
    nAGQ = s$nagq, optimizer = "bobyqa", converged_without_warning = is.null(messages),
    warnings = if (is.null(messages)) "" else paste(messages, collapse = "; "), minutes = minutes)
  cat(outcome, "| fitted in", minutes, "min | converged without warning:", is.null(messages), "\n")
}

write.csv(do.call(rbind, odds_ratios), file.path(out_dir, "glmer_odds_ratios.csv"), row.names = FALSE)
write.csv(do.call(rbind, info), file.path(out_dir, "glmer_model_info.csv"), row.names = FALSE)
cat("Wrote glmer_odds_ratios.csv and glmer_model_info.csv\n")
