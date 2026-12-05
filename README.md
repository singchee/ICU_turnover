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

## Current result (5 Dec 2026)

- **Extract:** 2,680,199 ICU admissions, 185 columns, January 2010 to 2025 (2025 is partial), 215 sites. No malformed rows.
- **Hospital outcomes:** mortality fell from 10.4% (2010) to 8.1% (2024), and the ANZROD SMR from 1.01 to 0.91.
- **Discharge delay:** the median rose from 1.0 h (2011) to 4.8 h (2024). After-hours discharges rose from about 15% to 19% from 2022.

## Data governance

No patient data is stored in this repository. `.gitignore` excludes data files, and nbstripout removes cell outputs before they are committed. `Output/` holds aggregates only: counts under 5 are suppressed, there are no single-patient extremes and no per-site rows. See `docs/data_decisions.md`.
