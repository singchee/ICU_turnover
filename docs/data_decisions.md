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

- **RALOS** is the Risk Adjusted Length of Stay ratio: observed ICU stay divided by predicted stay (ANZICS CORE Portal Reports Explained v6.4, p.11). A patient's predicted ICU hours are therefore `ICU_HRS / RALOS`. The planned exposure `ICU_HRS − RALOS` mixed hours with a ratio, so it was dropped.
- **Elective admission:** `ELECT_SURG = 1` and `PLAN_ICU = 1` (the team's usual definition, given by the user). Emergency: `ELECT_SURG = 0` or `PLAN_ICU = 0`. `PLAN_ICU` is recorded from 2016, so earlier elective-surgery admissions are "unclear".
- **Readmission:** `AdmEpisode = 1` marks an index admission later readmitted in the same hospital stay. Checked: `READMITTED = 1` count equals the count of `AdmEpisode ≥ 2` (121,093).
- **Index admissions:** `AdmEpisode` 0 or 1. Palliative care and organ donation (`TREAT_LMT` 3 or 4) are excluded, as are admissions not eligible for the SMR, following the ANZROD SMR rules (2024 CORE Report).
- **ICU type:** there is no hospital classification in extract 2416. `ICU_Public_Dataset.xlsx` has one, but under a different site code (`siteidn`) that cannot be linked to `DSITEID`.
