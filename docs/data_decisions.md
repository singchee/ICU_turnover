# Data decisions

Every choice about which sites, periods, fields or rows reach the analysis, with the date and the reason. Written to feed the methods and limitations sections.

## Source

- **Extract:** ANZICS CORE Adult Patient Database, request 2416 (`2416_APD.csv`, file dated 4 Dec 2026), held in the OneDrive data folder `Research/ANZICS Data`. Never copied into the repository.

## Privacy rules for outputs (5 Dec 2026)

- Anything in `Output/` is aggregate: counts, percentages, medians and quartiles. No row-level values, no single-patient extremes (minimum or maximum), and no per-site rows.
- Counts below 5 are written as `<5` (`SMALL_CELL` in `settings.py`). To be checked against the ANZICS CORE data agreement.
- Files that hold values from the data (column ranges, levels) are written to `ICU_turnover derived` in the data folder.
- Analysis scripts were written and revised by reading the aggregate files in `Output/` only; the raw extract was not opened in the AI-assisted session.
