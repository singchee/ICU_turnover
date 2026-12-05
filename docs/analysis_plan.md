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

## Exposure

Patient-level efficiency gain: `ICU_HRS − RALOS`, chosen by the user (5 Dec 2026). Negative values mean a stay shorter than expected. RALOS units are to be confirmed from the aggregate distributions (stage 3). Bands are fixed after stage 3 and before the model is run.

## Outcomes

- **Primary:** death in hospital after discharge alive from ICU to the ward (`DIED_HOSP = 1`).
- **Secondary:** ICU readmission later in the same hospital stay (`AdmEpisode = 1`, the first of several ICU episodes).

## Adjustment

- **Illness severity:** logit of ANZROD risk of death.
- **ICU type:** not in extract 2416. With ICU unit as a fixed effect, type is absorbed. If a `DSITEID` to hospital classification file is supplied, a second model replaces the unit fixed effect with ICU type, using a GEE clustered by site.
- **ICU unit:** `DSITEID` as a fixed effect.
- **Also:** `CARETYPE` (ICU or HDU admission) and year of admission as fixed effects.

## Subgroup (prespecified, added by the user 5 Dec 2026)

Elective vs emergency admission, using `ELECT_SURG`: 1 = ICU admission after elective surgery; 0 = all other admissions (emergency surgery and medical). It is in the current dictionary (v7 p.51), unlike the legacy `ELECT`. The model is fitted in each subgroup, and an interaction term (band × `ELECT_SURG`) tests whether the association differs.

## Model

Logistic regression, with standard errors clustered by site. Results are reported as odds ratios with 95% CIs for each band of efficiency gain against the reference band.

## Known limits

Patient-level LOS − RALOS reflects each patient's own course as well as unit efficiency. Complications lengthen stay and raise risk; the user chose this exposure knowing that (5 Dec 2026). Results are associations, not effects.
