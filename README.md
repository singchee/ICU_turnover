# ICU_turnover

Analysis of the ANZICS CORE Adult Patient Database (APD) extract (request 2416). Scripts are written and revised by reading aggregate outputs only. The raw extract lives in the OneDrive data folder and never enters this repository.

## Setup

```powershell
uv sync
.venv\Scripts\nbstripout --install   # strips notebook outputs on git add
```

`settings.py` finds the data folder (`OneDrive - nh.org.au/Research/ANZICS Data`) on Windows or Mac. Select the `.venv` interpreter as the notebook kernel. Each notebook runs top to bottom with **Restart & Run All**.

## Notebooks

| Notebook | What it does | Reads | Writes |
|---|---|---|---|
| `1 File structure check` | Streams the 2 GB extract; checks encoding, line endings, header and malformed rows; profiles each column's type and missingness | `2416_APD.csv` | `apd_column_profile.csv`, `apd_file_report.json` (data folder); `Output/File_Structure/` |
| `2 Executive summary` | Descriptive summary framed around ICU turnover: volume, case mix, outcomes, LOS, discharge delay, after-hours discharge; data checks | `2416_APD.csv`; `Output/File_Structure/` | `Output/Executive_Summary/` |
| `3 Efficiency cohort` | Builds the cohort for the efficiency question (funnel); checks RALOS and outcome definitions; crude outcomes by decile | `2416_APD.csv`; `Output/File_Structure/` | `efficiency_cohort.parquet` (data folder); `Output/Efficiency_Cohort/` |
| `4 Efficiency and outcome` | Logistic models of post-ICU death and ICU readmission by RALOS band, with unit and year fixed effects and site-clustered errors; elective vs emergency subgroup | `efficiency_cohort.parquet` | `Output/Efficiency_Model/` |

## Current result: efficiency and outcome (5 Dec 2026)

**Question** (`docs/analysis_plan.md`): is a stay shorter than the risk-adjusted predicted ICU stay linked to worse outcomes after ICU? The exposure is the RALOS ratio (observed / predicted ICU stay). The cohort is 2,249,008 adult index admissions discharged alive to the ward, 2010–2025. Models adjust for the logit of ANZROD, care type and year, with the ICU unit as a fixed effect, and errors are clustered by site. Odds ratios are against a stay within 25% of predicted (RALOS 0.8–1.25).

| RALOS band | Death in hospital after ICU, OR (95% CI) | ICU readmission, OR (95% CI) |
|---|---|---|
| < 0.5 (less than half the predicted stay) | 1.26 (1.20–1.31) | 1.22 (1.18–1.26) |
| 0.5–0.8 | 1.03 (0.99–1.06) | 1.10 (1.07–1.13) |
| 1.25–2 | 1.10 (1.06–1.14) | 1.13 (1.10–1.16) |
| ≥ 2 | 1.42 (1.37–1.48) | 1.40 (1.35–1.46) |

- **Shape:** the association is U-shaped. A stay modestly shorter than predicted (0.5–0.8) is not linked to post-ICU death and only slightly to readmission. A stay less than half the prediction is linked to 26% higher odds of post-ICU death and 22% higher odds of readmission.
- **Hours as the exposure:** observed − predicted hours give the same shape. More than 24 h early: death OR 1.17, readmission OR 1.43, against within 6 h of predicted.
- **Elective vs emergency (2017+):** the associations are stronger after elective surgery; the interaction is significant for both outcomes (p < 0.001). Very short elective stays: death OR 1.23 (1.04–1.46), readmission OR 1.30 (1.19–1.41). Very short emergency stays: death OR 1.19 (1.13–1.25), readmission OR 1.15 (1.11–1.19).
- **Caution:** these are associations. A patient's own LOS ratio reflects their course (complications lengthen stays), and ICU type is absorbed by the unit fixed effect, because extract 2416 has no hospital classification.

## Current result: extract summary (5 Dec 2026)

- **Extract:** 2,680,199 ICU admissions, 185 columns, January 2010 to 2025 (2025 is partial), 215 sites. No malformed rows.
- **Hospital outcomes:** mortality fell from 10.4% (2010) to 8.1% (2024), and the ANZROD SMR from 1.01 to 0.91.
- **Discharge delay:** the median rose from 1.0 h (2011) to 4.8 h (2024). After-hours discharges rose from about 15% to 19% from 2022.

## Audit

`audit/` is rebuilt from the Claude Code session transcripts. It records every tool call, every script run against the data, and every result returned to Claude. See `audit/README.md` for the verdict.

## Data governance

No patient data is stored in this repository. `.gitignore` excludes data files, and nbstripout removes cell outputs before they are committed. `Output/` holds aggregates only: counts under 5 are suppressed, there are no single-patient extremes and no per-site rows. See `docs/data_decisions.md`.
