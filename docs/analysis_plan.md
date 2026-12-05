# Analysis plan: ICU efficiency and patient outcome

Agreed 5 Dec 2026.

## Question

Is ICU efficiency gain, meaning a patient's ICU length of stay shorter than their risk-adjusted expected stay (ICU LOS − RALOS), associated with worse outcomes after ICU discharge, after adjusting for illness severity, ICU type and ICU unit?

## Population (exclusions applied in this order, each counted)

1. All records in extract 2416.
2. Age 16 or over.
3. Index ICU admissions only: the first ICU episode of the hospital stay (`AdmEpisode` 0 or 1). Readmission episodes are excluded, as in the ANZROD SMR.
4. Not admitted for palliative care or organ donation (`TREAT_LMT` not 3 or 4), as in the ANZROD SMR.
5. ANZROD risk of death available and the admission eligible for the SMR (`ANZRODIsSMR = 1`).
6. RALOS and ICU hours available.
7. Discharged alive from ICU to the ward (`ICU_OUTCM = 3`). ICU deaths and transfers to another ICU or hospital are excluded, because the outcome is measured after ICU discharge.
8. Hospital outcome known.

## Exposure (revised 5 Dec 2026)

RALOS in the extract is the Risk Adjusted Length of Stay ratio: observed ICU stay divided by predicted stay (ANZICS CORE). `ICU_HRS − RALOS` would mix hours with a ratio, so the user chose:

- **Primary:** RALOS ratio bands: <0.5, 0.5–0.8, **0.8–1.25 (reference)**, 1.25–2, ≥2 times the predicted stay. The cut-points are symmetric on the log scale around 1.
- **Secondary:** observed − predicted ICU hours, with predicted hours = `ICU_HRS / RALOS`. Bands: ≤−24 h, −24 to −6 h, **−6 to 6 h (reference)**, 6 to 24 h, >24 h.
- **Sensitivity:** log2(RALOS) as a continuous term (odds ratio per doubling of the ratio).
- **Dose-response (exploratory, added 5 Dec 2026 after the primary results were seen, at the user's request):** notebook 5. Fine bands across 0.5–2 (steps of 0.1 below 1, mirrored on the log scale above 1; reference 0.9–1.11), and a restricted cubic spline of log2(RALOS) with 5 knots at the 5th, 27.5th, 50th, 72.5th and 95th percentiles, drawn as the odds ratio against RALOS = 1. Deciles were not used: as categories they would model a curve, but their cut-points depend on the data and bunch near 1, so they are hard to read and compare across groups.

Bands were fixed in `settings.py` before any model was fitted.

## Outcomes

- **Primary:** death in hospital after discharge alive from ICU to the ward (`DIED_HOSP = 1`).
- **Secondary:** ICU readmission later in the same hospital stay (`AdmEpisode = 1`, the first of several ICU episodes).

## Adjustment

- **Illness severity:** logit of ANZROD risk of death.
- **ICU type:** not in extract 2416. With ICU unit as a fixed effect, type is absorbed. If a `DSITEID` to hospital classification file is supplied, a second model replaces the unit fixed effect with ICU type, using a GEE clustered by site.
- **ICU unit:** `DSITEID` as a fixed effect.
- **Also:** `CARETYPE` (ICU or HDU admission) and year of admission as fixed effects.

## Subgroup (prespecified, added by the user 5 Dec 2026)

Elective vs emergency admission, using the team's usual definition. Elective is a planned ICU admission after elective surgery (`ELECT_SURG = 1` and `PLAN_ICU = 1`, dictionary v7 p.51–52). Emergency is any other admission (`ELECT_SURG = 0` or `PLAN_ICU = 0`). Because `PLAN_ICU` is recorded from 2016, the subgroup analysis uses admissions from 2017 on (user decision, 5 Dec 2026). The model is fitted in each subgroup, and an interaction term (band × `ELECT_SURG`) tests whether the association differs.

## Model

Logistic regression, with standard errors clustered by site. Results are reported as odds ratios with 95% CIs for each band of efficiency gain against the reference band.

## Known limits

Patient-level LOS − RALOS reflects each patient's own course as well as unit efficiency. Complications lengthen stay and raise risk; the user chose this exposure knowing that (5 Dec 2026). Results are associations, not effects.
