# ICU_turnover

Analysis of the ANZICS CORE Adult Patient Database (APD) extract (request 2416). Scripts are written and revised by reading aggregate outputs only. The raw extract lives in the OneDrive data folder and never enters this repository.

## Setup

```powershell
uv sync
.venv\Scripts\nbstripout --install   # strips notebook outputs on git add
```

Notebooks 4 and 5 share the model code in `fixed_effects_logit.py`. Notebook 4 also runs `glmer_random_intercept.R` (needs R with lme4, arrow and jsonlite; about 2 h on the full cohort). `settings.py` finds the data folder (`OneDrive - nh.org.au/Research/ANZICS Data`) on Windows or Mac. Select the `.venv` interpreter as the notebook kernel. Each notebook runs top to bottom with **Restart & Run All**.

## Notebooks

| Notebook | What it does | Reads | Writes |
|---|---|---|---|
| `1 File structure check` | Streams the 2 GB extract; checks encoding, line endings, header and malformed rows; profiles each column's type and missingness | `2416_APD.csv` | `apd_column_profile.csv`, `apd_file_report.json` (data folder); `Output/File_Structure/` |
| `2 Executive summary` | Descriptive summary framed around ICU turnover: volume, case mix, outcomes, LOS, discharge delay, after-hours discharge; data checks | `2416_APD.csv`; `Output/File_Structure/` | `Output/Executive_Summary/` |
| `3 Efficiency cohort` | Builds the cohort for the efficiency question (funnel); checks RALOS and outcome definitions; crude outcomes by decile | `2416_APD.csv`; `Output/File_Structure/` | `efficiency_cohort.parquet` (data folder); `Output/Efficiency_Cohort/` |
| `4 Efficiency and outcome` | Logistic models of post-ICU death and ICU readmission by RALOS band, with unit and year fixed effects and site-clustered errors; random-intercept sensitivity; subgroups: elective surgery vs not (every year), planned elective surgery vs emergency (2017+) | `efficiency_cohort.parquet` | `Output/Efficiency_Model/` |
| `5 Efficiency dose-response` | Shape of the association: RALOS in fine bands across 0.5–2, and a restricted cubic spline of log2(RALOS); same adjustment as notebook 4 (exploratory) | `efficiency_cohort.parquet` | `Output/Efficiency_Dose_Response/` |

## Results

Results are not kept in this repository. All aggregate tables, figures and the audit trail are written to the OneDrive folder `Research/ICU Efficiency Outcomes Outputs` (`RESULTS_DIR` in `settings.py`):

- `Output/<notebook>/`: aggregate tables and figures, one subfolder per notebook
- `audit/`: the audit trail built from the Claude Code session transcripts (`FINDINGS.md` gives the verdict)

## Data governance

No patient data is stored in this repository. `.gitignore` excludes data files, and nbstripout removes cell outputs before they are committed. The results folder holds aggregates only: counts under 5 are suppressed, there are no single-patient extremes and no per-site rows. See `docs/data_decisions.md`.
