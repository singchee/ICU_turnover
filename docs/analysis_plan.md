# Analysis plan: ICU efficiency and patient outcome

Agreed 5 Dec 2026; updated 9 Dec 2026. Each item says which notebook carries it out. Results are in OneDrive `Research/ICU Efficiency Outcomes Outputs/Output`, not in this repository.

## Question

Is ICU efficiency gain, meaning a patient's ICU length of stay shorter than their risk-adjusted predicted stay, associated with worse outcomes after ICU discharge, after adjusting for illness severity, ICU type and ICU unit? (The question as first put used ICU LOS − RALOS; RALOS turned out to be a ratio, so the exposure was revised, below.)

## Population (notebook 3; exclusions applied in this order, each counted in `funnel.csv`)

1. All records in extract 2416.
2. Age 16 or over.
3. Index ICU admissions only: the first ICU episode of the hospital stay (`AdmEpisode` 0 or 1). Readmission episodes are excluded, as in the ANZROD SMR.
4. Not admitted for palliative care or organ donation (`TREAT_LMT` not 3 or 4), as in the ANZROD SMR.
5. ANZROD risk of death available and the admission eligible for the SMR (`ANZRODIsSMR = 1`).
6. RALOS and ICU hours available.
7. Discharged alive from ICU to the ward (`ICU_OUTCM = 3`). ICU deaths and transfers to another ICU or hospital are excluded, because the outcome is measured after ICU discharge.
8. Hospital outcome known.

## Exposure (revised 5 Dec 2026; notebooks 4 and 5)

RALOS in the extract is the Risk Adjusted Length of Stay ratio: observed ICU stay divided by predicted stay (ANZICS CORE). `ICU_HRS − RALOS` would mix hours with a ratio, so the user chose:

- **Primary:** RALOS ratio bands: <0.5, 0.5–0.8, **0.8–1.25 (reference)**, 1.25–2, ≥2 times the predicted stay. The cut-points are symmetric on the log scale around 1.
- **Secondary:** observed − predicted ICU hours, with predicted hours = `ICU_HRS / RALOS`. Bands: ≤−24 h, −24 to −6 h, **−6 to 6 h (reference)**, 6 to 24 h, >24 h.
- **Sensitivity:** log2(RALOS) as a continuous term (odds ratio per doubling of the ratio).
- **Dose-response (exploratory, added 5 Dec 2026 after the primary results were seen, at the user's request):** notebook 5. Fine bands across 0.5–2 (steps of 0.1 below 1, mirrored on the log scale above 1; reference 0.9–1.11), with the tails split at 0.25, 0.33 and 0.4 and at 2.5, 3 and 4 (6 Dec 2026, because single open-ended tail bands held 13% and 19% of the cohort), and a restricted cubic spline of log2(RALOS) with 5 knots at the 5th, 27.5th, 50th, 72.5th and 95th percentiles, drawn as the odds ratio against RALOS = 1. Deciles were not used: as categories they would model a curve, but their cut-points depend on the data and bunch near 1, so they are hard to read and compare across groups.

The primary, secondary and sensitivity bands were fixed in `settings.py` before any model was fitted; the fine bands were not.

## Outcomes

- **Primary:** death in hospital after discharge alive from ICU to the ward (`DIED_HOSP = 1`).
- **Secondary:** ICU readmission later in the same hospital stay (`AdmEpisode = 1`, the first of several ICU episodes).

## Adjustment

- **Illness severity:** logit of ANZROD risk of death.
- **ICU type:** not in extract 2416. With ICU unit as a fixed effect, type is absorbed. If a `DSITEID` to hospital classification file is supplied, a second model replaces the unit fixed effect with ICU type, using a GEE clustered by site.
- **ICU unit:** `DSITEID` as a fixed effect.
- **Also:** year of admission as a fixed effect. `CARETYPE` (ICU or HDU admission) was in the first models and removed on 6 Dec 2026 at the user's decision, because ANZROD largely captures it (ventilation and severity); results to 5 Dec 2026 include it.

## Subgroups

Two comparisons, both defined in `subgroups()` in `fixed_effects_logit.py` so that notebooks 4 and 5 use the same rows:

1. **Elective surgery vs not elective surgery** (added by the user 9 Dec 2026). Elective surgery is `ELECT_SURG = 1`, the comparison group `ELECT_SURG = 0`, whatever `PLAN_ICU` says. Because it does not need `PLAN_ICU`, it uses every year (2010–2025). Admissions with `ELECT_SURG` blank are left out.
2. **Planned elective surgery vs emergency, 2017 onward** (prespecified, added by the user 5 Dec 2026). This is the team's usual definition. Planned elective surgery is a planned ICU admission after elective surgery (`ELECT_SURG = 1` and `PLAN_ICU = 1`, dictionary v7 p.51–52). Emergency is any other admission (`ELECT_SURG = 0` or `PLAN_ICU = 0`). Because `PLAN_ICU` is recorded from 2016, this comparison uses admissions from 2017 on (user decision, 5 Dec 2026).

An admission after elective surgery with an unplanned ICU admission (`ELECT_SURG = 1`, `PLAN_ICU = 0`) is in the elective-surgery group of comparison 1 but the emergency group of comparison 2.

For each comparison, the primary model (RALOS bands) is fitted in each group (notebook 4). A joint Wald test of the band × group interaction terms, on the two groups combined, tests whether the association differs. Results: `table_subgroup_odds_ratios.csv` and `interaction_tests.csv`. Notebook 5 also draws the fine bands and spline in every group.

## Model (notebook 4)

Logistic regression:

`outcome ~ exposure + anzrod_logit + year + unit`, with year and unit as fixed effects and standard errors clustered by unit (R equivalent: `glm(..., family = binomial)` with `sandwich::vcovCL(cluster = ~unit)`).

- **Model 1:** RALOS band (primary). **Model 2:** observed − predicted hours band. **Model 3:** log2(RALOS).
- Fitted by Newton–Raphson in `fixed_effects_logit.py` (statsmodels ran out of memory); checked against statsmodels on simulated data.
- Units with no events for an outcome have no finite fixed effect and are dropped for that outcome (counted in `model_info.csv`).
- Results: odds ratios with 95% CIs for each band against the reference (`table_adjusted_odds_ratios.csv`).

## Sensitivity analyses

| Analysis | What changes | Where |
|---|---|---|
| Continuous exposure | log2(RALOS), odds ratio per doubling | notebook 4, Model 3 |
| Exposure in hours | Observed − predicted ICU hours bands | notebook 4, Model 2 |
| Unit as a random intercept | `lme4::glmer(... + (1 \| unit), nAGQ = 0, bobyqa)`, the settings of the ANZICS COVID paper script (`nAGQ = 1` until 9 Dec 2026); also gives the unit variance and median odds ratio | notebook 4, via `glmer_random_intercept.R` |
| ICU type | GEE with hospital classification in place of the unit; runs only if `site_classification.csv` is supplied (not yet available) | notebook 4, section 6 |
| Dose-response (exploratory) | Fine bands and restricted cubic spline | notebook 5 |
| Spline without the shortest stays (post hoc, 9 Dec 2026) | Spline refitted without RALOS < 0.25 (the bottom fine band, below the first knot at 0.34), same knots, every group | notebook 5, section 5 |

## Known limits

Patient-level LOS − RALOS reflects each patient's own course as well as unit efficiency. Complications lengthen stay and raise risk; the user chose this exposure knowing that (5 Dec 2026). Results are associations, not effects.
