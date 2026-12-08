# Data decisions

Every choice about which sites, periods, fields or rows reach the analysis, with the date and the reason. Written to feed the methods and limitations sections.

## Source

- **Extract:** ANZICS CORE Adult Patient Database, request 2416 (`2416_APD.csv`, file dated 4 Dec 2026), held in the OneDrive data folder `Research/ANZICS Data`. Never copied into the repository.

## Privacy rules for outputs (5 Dec 2026)

- Anything in `Output/` is aggregate: counts, percentages, medians and quartiles. No row-level values, no single-patient extremes (minimum or maximum), and no per-site rows.
- Counts below 5 are written as `<5` (`SMALL_CELL` in `settings.py`). To be checked against the ANZICS CORE data agreement.
- Files that hold values from the data (column ranges, levels) are written to `ICU_turnover derived` in the data folder.
- Analysis scripts were written and revised by reading the aggregate files in `Output/` only; the raw extract was not opened in the AI-assisted session.

## Efficiency question (5 Dec 2026)

- **Elective-surgery subgroup (9 Dec 2026, user request):** a second subgroup comparison, `ELECT_SURG = 1` vs `ELECT_SURG = 0`, every year, alongside the planned elective surgery (`ELECT_SURG = 1` and `PLAN_ICU = 1`) vs emergency comparison from 2017. `ELECT_SURG` (elective surgery) is used rather than `ELECT` (elective admission), as the user specified; the two disagree in 88,875 records of the full extract (notebook 3, `checks.csv`). The cohort file stores these columns as nullable types, so a blank `ELECT_SURG` is placed in neither group.
- **RALOS** is the Risk Adjusted Length of Stay ratio: observed ICU stay divided by predicted stay (ANZICS CORE Portal Reports Explained v6.4, p.11). A patient's predicted ICU hours are therefore `ICU_HRS / RALOS`. The planned exposure `ICU_HRS − RALOS` mixed hours with a ratio, so it was dropped.
- **Elective admission:** `ELECT_SURG = 1` and `PLAN_ICU = 1` (the team's usual definition, given by the user). Emergency: `ELECT_SURG = 0` or `PLAN_ICU = 0`. `PLAN_ICU` is recorded from 2016, so earlier elective-surgery admissions are "unclear".
- **Readmission:** `AdmEpisode = 1` marks an index admission later readmitted in the same hospital stay. Checked: `READMITTED = 1` count equals the count of `AdmEpisode ≥ 2` (121,093).
- **Index admissions:** `AdmEpisode` 0 or 1. Palliative care and organ donation (`TREAT_LMT` 3 or 4) are excluded, as are admissions not eligible for the SMR, following the ANZROD SMR rules (2024 CORE Report).
- **ICU type:** there is no hospital classification in extract 2416. `ICU_Public_Dataset.xlsx` has one, but under a different site code (`siteidn`) that cannot be linked to `DSITEID`.
- **Model fitting:** logistic models with about 230 parameters on 2.2 M rows are fitted by a Newton–Raphson routine in `fixed_effects_logit.py` (moved out of notebook 4 on 5 Dec 2026 so notebook 5 uses the same code), because the statsmodels GLM ran out of memory. It uses step-halving, a linear predictor capped at ±30, and the sandwich variance clustered by site with the statsmodels small-sample factor. Checked against statsmodels GLM on simulated data: odds ratios identical, standard errors equal to within 1e-10 (5 Dec 2026).
- **Random-intercept sensitivity (5 Dec 2026):** Model 1 refitted with `lme4::glmer(... + (1 | unit), nAGQ = 1, bobyqa)` to match the ANZICS SES and post-COVID mortality papers. Run from notebook 4 by `Rscript` (`glmer_random_intercept.R`, R 4.6.2, lme4 2.1.0); rpy2 was not used because on Windows it needs Rtools (`make`) even for the prebuilt wheel. Settings go to R as a JSON file, because Rscript on Windows breaks arguments that contain double quotes. Tested on simulated data first. On the cohort, each fit took about 50-60 min and converged without warning; odds ratios matched the fixed-effect model to 2 decimals.
- **glmer changed to `nAGQ = 0` (9 Dec 2026):** the paper script the user pointed to (github.com/singchee/ANZICS_COVID, `2 Mixed effect regression & Plots`) uses `glmer(..., control = glmerControl(optimizer = "bobyqa"), nAGQ = 0)`, not `nAGQ = 1` as stated above. With `nAGQ = 0` the fixed effects are estimated in the PIRLS step and only the unit variance is optimised, which is why the paper models ran in about 10 min. Set by `GLMER_NAGQ` in `settings.py`; results to 6 Dec 2026 used `nAGQ = 1`. The paper models also differ in other ways (ANZROD risk not its logit, hospital classification, a continuous month term); those were not copied, because this model mirrors the fixed-effect primary model.
- **Care type removed from all models (6 Dec 2026, user decision):** `CARETYPE` (ICU vs HDU planned on admission) is largely captured by ANZROD. Removed from `fixed_effects_logit.py`, `glmer_random_intercept.R` and the ICU-type GEE.
- **Spline:** restricted cubic spline basis (Harrell), linear beyond the outer knots. Checked on simulated data: basis linear in both tails, and fitted curve and clustered SE identical to statsmodels GLM (SE within 1e-8) (5 Dec 2026).
- **Left-tail spline sensitivity (9 Dec 2026, user request, post hoc):** the spline is refitted without RALOS < 0.25 (`SPLINE_SENSITIVITY_MIN_RALOS`). Below the first knot the spline is a straight line, so a small extreme band can set its slope; in planned elective surgery that band has 3,111 admissions and 49 deaths.
- **Fine bands were chosen after the primary results were seen**, so notebook 5 is exploratory; the primary bands in notebook 4 stay as prespecified.
- **Units with no outcome events** have no finite fixed effect, so they are dropped for that outcome and counted in `model_info.csv`.

## Where results are stored (5 Dec 2026)

- At the user's request, results moved out of the repository to OneDrive secure storage: `Research/ICU Efficiency Outcomes` (`RESULTS_DIR` in `settings.py`); the folder was later renamed `ICU Efficiency Outcomes Outputs` (found 9 Dec 2026). Aggregates go to `Output/`, the audit trail to `audit/`. Both are git-ignored.
- Commits before 5 Dec 2026 14:45 (up to `f565f40`) contain aggregate tables in `Output/` and the committed part of `audit/`. Those remain in the GitHub history unless it is rewritten.
