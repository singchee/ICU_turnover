# Progress

One entry per loop: what ran, what was read (aggregates in `Output/` only), what changed.

## 5 Dec 2026, loop 1: structure check (notebook 1)
- **Ran:** notebook 1 on the full extract.
- **Read:** `Output/File_Structure/`.
- **Found:** 2,680,199 records, 185 columns, no malformed rows. `PatientID` and `DSLK581` (linkage key) are identifiers and are never read.

## 5 Dec 2026, loop 2: executive summary (notebook 2)
- **Ran:** notebook 2.
- **Read:** `Output/Executive_Summary/`.
- **Found:**
  - 2025 is a partial year.
  - 1% of records are under 16.
  - Discharge delay was recorded for only 7% of 2010 records.
  - Discharge delay is rising (median 1.0 h in 2011 to 4.8 h in 2024), and after-hours discharge rose from 15% to 19%.
- **Next:** pass 2 of the summary (adult funnel, complete years, delay among live discharges) is paused for the efficiency question.

## 5 Dec 2026, loop 3: efficiency cohort (notebook 3)
- **Ran:** notebook 3.
- **Read:** `Output/Efficiency_Cohort/`.
- **Found:**
  - The funnel leaves 2,249,008 index admissions, discharged alive to the ward, from 215 sites.
  - The readmission definition holds: `READMITTED = 1` count = `AdmEpisode ≥ 2` count = 121,093.
  - RALOS is a ratio, not hours: median 1.03 against median ICU_HRS 42 h, and it rises from 0.96 (2010) to 1.11 (2024). The ANZICS CORE Portal Reports Explained v6.4 confirms the RALOS ratio is observed ICU stay divided by predicted stay. So `ICU_HRS − RALOS` is effectively ICU_HRS, and the exposure must be redefined (asked the user).
  - `PLAN_ICU` exists from 2016. Before 2017, elective-surgery admissions are mostly "unclear" for the elective (`ELECT_SURG` 1 and `PLAN_ICU` 1) vs emergency subgroup.

## 5 Dec 2026, loop 4: efficiency models (notebook 4)
- **Ran:** notebook 4, three runs.
  1. The statsmodels GLM ran out of memory (2.2 M rows × 230 columns). It was replaced by a Newton–Raphson fit with site-clustered sandwich errors, which matched statsmodels exactly on simulated data.
  2. The second run hit a singular step. A diagnostic (aggregate only, `Output/_diagnostics/design_rank.csv`) showed the design is full rank (230/230), so step-halving and a capped linear predictor were added; the fit still matched statsmodels exactly on simulated data.
  3. The third run converged.
- **Read:** `Output/Efficiency_Model/`.
- **Found:** a U-shaped association. RALOS < 0.5: post-ICU death OR 1.26 (1.20–1.31), readmission OR 1.22 (1.18–1.26). RALOS ≥ 2: OR 1.42 and 1.40. Stronger after elective surgery (interaction p < 0.001 for both outcomes). Some units were dropped for having no events: 7 for post-ICU death and 5 for readmission overall, and 23 in the elective post-ICU death model.
- **Audit:** `audit/` rebuilt from the session transcripts.

## 9 Dec 2026, loop 5: elective-surgery subgroups; glmer settings (notebooks 4 and 5)
- **Changed:**
  - Added a second subgroup comparison at the user's request: elective surgery (`ELECT_SURG = 1`) vs not (`ELECT_SURG = 0`), every year. It sits beside planned elective surgery (`ELECT_SURG = 1` and `PLAN_ICU = 1`) vs emergency, 2017+.
  - Both comparisons are defined once, in `subgroups()` in `fixed_effects_logit.py`. New `table_subgroup_odds_ratios.csv`, and a 2 × 2 forest plot.
  - glmer changed from `nAGQ = 1` to `nAGQ = 0`, the setting in the ANZICS COVID paper script.
  - `RESULTS_DIR` updated for the renamed folder `ICU Efficiency Outcomes Outputs`.
  - nbstripout reinstalled: its filter still pointed to the old repository path.
  - First run failed: the cohort file's nullable columns give NA, not False, for a blank `ELECT_SURG`. Fixed in `subgroups()`, and the simulated-data test now uses nullable types.
  - These are also the first full runs since `CARETYPE` was removed (6 Dec).
- **Read:** `Output/Efficiency_Model/` (`table_subgroup_odds_ratios.csv`, `interaction_tests.csv`, `model_info.csv`, `table_adjusted_odds_ratios.csv`, `glmer_model_info.csv`, `fixed_vs_random_intercept.csv`, `odds_ratios.png`); `Output/Efficiency_Dose_Response/` (`spline_tests.csv`, `dose_response.png`). `spline_curve.csv` was flagged by the guard only for its row count (82 grid points × 10 curves, model output) and was not opened.
- **Found:**
  - **Whole cohort, without care type:** RALOS < 0.5 OR 1.26 (1.21–1.32) for post-ICU death and 1.22 for readmission; RALOS ≥ 2 OR 1.41 and 1.40. These are almost unchanged from the 5 Dec results, which adjusted for care type.
  - **glmer with `nAGQ = 0`:** 2–3 min per outcome, against 50–60 min with `nAGQ = 1`. Odds ratios are identical to the fixed-effect model to 2 decimals. The median odds ratio between units is 1.36 for death and 1.51 for readmission.
  - **Elective surgery (n ≈ 980,000):**
    - Long stays carry much more risk than in other admissions: RALOS ≥ 2 OR 2.23 (2.04–2.43) for death, against 1.30 (1.25–1.35) without elective surgery. RALOS 1.25–2: 1.25 against 1.05.
    - Short stays carry similar risk in both groups: RALOS < 0.5 OR 1.16 (1.04–1.29) against 1.22 (1.17–1.27).
    - Interaction p < 0.001 for both outcomes.
  - **Planned elective surgery 2017+:** almost the same as elective surgery (RALOS ≥ 2 OR 2.27; RALOS < 0.5 OR 1.23), so the two definitions agree.
  - **Units dropped for no events:** up to 23 units in the planned-elective death model (3,334 events).

## 9 Dec 2026, loop 6: left-tail spline sensitivity (notebook 5)
- **Asked:** does the left end of the planned-elective death curve flatten without the shortest stays?
- **Changed:** notebook 5 section 5 refits the spline without RALOS < 0.25, with the same knots, in every group. It writes `spline_left_tail_sensitivity.csv` and `dose_response_left_tail.png`.
- **Read:** `spline_left_tail_sensitivity.csv`, `model_info.csv`, `dose_response_left_tail.png`.
- **Found:**
  - **Planned elective surgery, death, partly:**
    - At RALOS 0.25 the odds ratio falls from 1.35 (1.15–1.60) to 1.23 (0.93–1.61).
    - At 0.33 it falls from 1.28 to 1.21 (1.01–1.46).
    - At 0.5 it is unchanged at 1.19.
    - So the steep left tip came mainly from the 49 deaths below 0.25. A modest raised risk (about 1.2) remains for stays well under predicted, with wide CIs.
  - **Elective surgery overall:** the same pattern, 1.21 to 1.10 (0.92–1.32) at 0.25.
  - **Unchanged:** the whole cohort and the non-elective groups.
  - **Readmission:** the left tail gets slightly steeper, not flatter.
  - **Right side:** identical in every group.
- **Figure (9 Dec 2026, user request):** `dose_response_planned_elective.png`, planned elective surgery 2017+ only. Two panels: death in hospital after ICU, and ICU readmission. Each shows the spline (95% CI), the fine bands and the fit without RALOS < 0.25 (dashed), with titles, a legend, direction arrows and a footnote on the adjustment.
