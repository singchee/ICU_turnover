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
