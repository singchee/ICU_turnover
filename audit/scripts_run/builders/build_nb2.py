from nbtools import write_notebook

cells = []
md = lambda s: cells.append(("md", s))
code = lambda s: cells.append(("code", s))

md(r'''
# 2 Executive summary

A descriptive summary of the whole APD extract, framed around ICU turnover: how many admissions and from how many sites, who the patients are, how they fared, and how quickly beds turn over (length of stay, discharge delay, after-hours discharge, readmission). It also counts data problems that later notebooks must handle. **Exploratory**: descriptive only, no hypothesis tests.

- **Reads:** `2416_APD.csv` (data folder); `file_summary.csv`, `column_summary.csv` (from notebook 1)
- **Writes:** in `Output/Executive_Summary`: `data_checks.csv`, `code_frequencies.csv`, `numeric_distributions.csv`, `by_year.csv`, `sites_by_year.csv`, `discharge_timing.csv`, and figures

Hospital, site and patient values are never printed or drawn. Every count below 5 is written as `<5`. Patient identifiers (`PatientID`, `DSLK581`) are not read.
''')

code(r'''
# Libraries and the shared paths and study-design numbers (settings.py); versions printed so a rerun can be matched
%load_ext autotime
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from settings import *

print("pandas", pd.__version__, "| numpy", np.__version__, "| matplotlib", matplotlib.__version__)

# notebook 1 must have run: its file summary gives the record count to check against
structure_dir = OUTPUT_DIR / "File_Structure"
if not (structure_dir / "file_summary.csv").is_file():
    raise ValueError("Output/File_Structure/file_summary.csv is missing: run notebook 1 first")
file_summary = pd.read_csv(structure_dir / "file_summary.csv", index_col="item")["value"]
column_summary = pd.read_csv(structure_dir / "column_summary.csv")
expected_records = int(file_summary["records_parsed"])

OUT = OUTPUT_DIR / "Executive_Summary"
OUT.mkdir(parents=True, exist_ok=True)
''')

md(r'''
## 1. Load the columns the summary needs

Only the columns used below are read. The identifiers `PatientID` and `DSLK581` (the statistical linkage key) are never read. `DSITEID` is read only to count sites and to describe how admissions spread across sites; no site is ever shown on its own.

Codes are kept as whole numbers with blanks allowed, so a missing value is never mistaken for a code.
''')

code(r'''
# read the selected columns; codes as whole numbers, measurements as decimals, timestamps parsed afterwards
CODE_COLUMNS = ["IcuAdmitYYYY", "ICUAdmitMonth", "ICUAdmitweekday", "ICUAdmitHour", "ICUDisYYYY", "ICUDisweekday",
                "ICUDisHour", "HOSP_SRCE", "HOSP_OUTCM", "ICU_SRCE", "ICU_OUTCM", "READMITTED", "AdmEpisode",
                "DIED_ICU", "DIED_HOSP", "ELECT", "ELECT_SURG", "CARETYPE", "TREAT_LMT", "CARDARREST", "INDIGENOUS",
                "VENTILATED", "FRAILTY", "PANDEMIC", "ANZRODisincluded", "ANZRODIsSMR", "Apache3IsIncluded",
                "Apache3IsSMR", "COVID_pneumonitis_derived", "Apache3Score", "Apache2Score", "sofa_score_derived",
                "AP3DIAG"]
MEASURE_COLUMNS = ["AGE", "ICU_HRS", "HOSP_HRS", "PRE_ICU_HRS", "DISCHARGE_DELAY_HRS", "READMISSION_LAG_HRS",
                   "ANZRODRiskOfDeath", "Apache3RiskOfDeath"]
TEXT_COLUMNS = ["DSITEID", "SEX", "ICUAdmitFinYr"]
TIME_COLUMNS = ["ICU_AD_DTM", "ICU_DS_DTM", "ICU_DS_DEC_DTM"]
wanted = CODE_COLUMNS + MEASURE_COLUMNS + TEXT_COLUMNS + TIME_COLUMNS

if set(wanted) & set(IDENTIFIER_COLUMNS):
    raise ValueError("an identifier column is in the read list: remove it")
missing_columns = sorted(set(wanted) - set(column_summary["column"]))
if missing_columns:
    raise ValueError(f"columns not in the extract (see notebook 1): {missing_columns}")

dtypes = {c: "float64" for c in CODE_COLUMNS + MEASURE_COLUMNS} | {c: "string" for c in TEXT_COLUMNS + TIME_COLUMNS}
apd = pd.read_csv(APD_FILE, encoding="utf-8-sig", usecols=wanted, dtype=dtypes, engine="pyarrow")
for c in CODE_COLUMNS:
    apd[c] = apd[c].astype("Int64")
for c in TIME_COLUMNS:
    apd[c] = pd.to_datetime(apd[c], format="ISO8601", errors="coerce")

print("Records read:", f"{len(apd):,}", f"| expected from notebook 1: {expected_records:,}")
if len(apd) != expected_records:
    raise ValueError("record count differs from notebook 1: rerun notebook 1, then this one")
print("Columns read:", apd.shape[1], f"(should be {len(wanted)})")
''')

md(r'''
## 2. Small-cell rule and summary helpers

Every count written to `Output/` goes through `suppress`, which writes counts from 1 to `SMALL_CELL - 1` as `<5`; the matching percentage is left blank. Percentiles are reported instead of minimum and maximum, because an extreme value belongs to a single patient.
''')

code(r'''
# helpers used in every table below
def suppress(n):
    """Count as written to Output/: '<5' for 1 to SMALL_CELL - 1."""
    n = int(n)
    return f"<{SMALL_CELL}" if 0 < n < SMALL_CELL else n


def count_share(s: pd.Series, name: str) -> pd.DataFrame:
    """Count and % of each code, blanks included, small counts suppressed."""
    vc = s.value_counts(dropna=False).sort_index()
    out = pd.DataFrame({"column": name, "code": ["missing" if pd.isna(k) else str(k) for k in vc.index],
                        "n": vc.to_numpy()})
    out["pct"] = (100 * out["n"] / out["n"].sum()).round(2)
    small = (out["n"] > 0) & (out["n"] < SMALL_CELL)
    out.loc[small, "pct"] = np.nan
    out["n"] = out["n"].map(suppress)
    return out


def distribution(s: pd.Series, name: str) -> dict:
    """Missingness, mean and percentiles of one measurement."""
    x = s.dropna()
    q = x.quantile([0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99]) if len(x) >= SMALL_CELL else pd.Series(dtype=float)
    return {"column": name, "n": suppress(len(x)), "pct_missing": round(100 * s.isna().mean(), 2),
            "mean": round(x.mean(), 3) if len(x) >= SMALL_CELL else np.nan,
            **{f"p{int(p * 100)}": round(v, 3) for p, v in q.items()},
            "n_negative": suppress((x < 0).sum()), "n_zero": suppress((x == 0).sum())}


def pct(mask: pd.Series, denominator: pd.Series) -> float:
    """% of rows where mask is True, among rows where denominator is True."""
    mask, denominator = mask.fillna(False).astype(bool), denominator.fillna(False).astype(bool)
    d = int(denominator.sum())
    return round(100 * int((mask & denominator).sum()) / d, 2) if d >= SMALL_CELL else np.nan


def style_axes(ax) -> None:
    """Remove the top and right spines."""
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
''')

md(r'''
## 3. Data checks

Each check counts rows that break a rule, so later notebooks know what to handle. Nothing is removed here. Recomputed ICU hours (discharge time minus admission time) are compared with the supplied `ICU_HRS`, allowing one hour for rounding and daylight-saving changes.
''')

code(r'''
# counts of rows that break simple rules; (should be 0) where the rule cannot be broken in real care
icu_hrs_recomputed = (apd["ICU_DS_DTM"] - apd["ICU_AD_DTM"]).dt.total_seconds() / 3600
delay_recomputed = (apd["ICU_DS_DTM"] - apd["ICU_DS_DEC_DTM"]).dt.total_seconds() / 3600
checks = [
    ("Age below ADULT_AGE", apd["AGE"] < ADULT_AGE, "small"),
    ("Age missing", apd["AGE"].isna(), "small"),
    ("Age 110 or over", apd["AGE"] >= 110, "0"),
    ("ICU admission time missing", apd["ICU_AD_DTM"].isna(), "0"),
    ("ICU discharge time missing", apd["ICU_DS_DTM"].isna(), "small"),
    ("ICU discharge before admission", icu_hrs_recomputed < 0, "0"),
    ("ICU_HRS negative", apd["ICU_HRS"] < 0, "0"),
    ("ICU_HRS differs from recomputed hours by more than 1", (apd["ICU_HRS"] - icu_hrs_recomputed).abs() > 1, "small"),
    ("ICU_HRS over 365 days", apd["ICU_HRS"] > 365 * 24, "small"),
    ("HOSP_HRS shorter than ICU_HRS by more than 1 hour", apd["HOSP_HRS"] < apd["ICU_HRS"] - 1, "0"),
    ("Discharge decision after ICU discharge", delay_recomputed < 0, "0"),
    ("DISCHARGE_DELAY_HRS differs from recomputed delay by more than 1", (apd["DISCHARGE_DELAY_HRS"] - delay_recomputed).abs() > 1, "small"),
    ("Died in ICU but alive at hospital discharge", (apd["DIED_ICU"] == 1) & (apd["DIED_HOSP"] == 0), "0"),
    ("Died in ICU but has a discharge-ready time", (apd["DIED_ICU"] == 1) & apd["ICU_DS_DEC_DTM"].notna(), "small"),
    ("ANZROD risk outside 0 to 1", (apd["ANZRODRiskOfDeath"] < 0) | (apd["ANZRODRiskOfDeath"] > 1), "0"),
    ("Readmission flag set but AdmEpisode is 1", (apd["READMITTED"] == 1) & (apd["AdmEpisode"] == 1), "small"),
    ("ICU discharge year before admission year", apd["ICUDisYYYY"] < apd["IcuAdmitYYYY"], "0"),
]
data_checks = pd.DataFrame([{"check": label, "n": suppress(mask.fillna(False).sum()),
                             "pct": round(100 * mask.fillna(False).mean(), 3), "expected": expected}
                            for label, mask, expected in checks])
data_checks.loc[data_checks["n"] == f"<{SMALL_CELL}", "pct"] = np.nan
data_checks.to_csv(OUT / "data_checks.csv", index=False)
print(data_checks.to_string(index=False))
''')

md(r'''
## 4. Code frequencies

Every coded field, with blanks shown as `missing`. Codes are shown as supplied; labels come from the APD data dictionary and are added once checked against it.
''')

code(r'''
# counts and shares of each code in each coded field
FREQUENCY_COLUMNS = ["SEX", "ICUAdmitFinYr", "IcuAdmitYYYY", "ELECT", "ELECT_SURG", "CARETYPE", "ICU_SRCE", "HOSP_SRCE",
                     "ICU_OUTCM", "HOSP_OUTCM", "DIED_ICU", "DIED_HOSP", "READMITTED", "AdmEpisode", "TREAT_LMT",
                     "CARDARREST", "INDIGENOUS", "VENTILATED", "FRAILTY", "PANDEMIC", "COVID_pneumonitis_derived",
                     "ANZRODisincluded", "ANZRODIsSMR", "Apache3IsIncluded", "Apache3IsSMR"]
code_frequencies = pd.concat([count_share(apd[c], c) for c in FREQUENCY_COLUMNS], ignore_index=True)
code_frequencies.to_csv(OUT / "code_frequencies.csv", index=False)
print("Fields:", len(FREQUENCY_COLUMNS), "| rows written:", len(code_frequencies),
      "| suppressed counts:", int((code_frequencies["n"] == f"<{SMALL_CELL}").sum()))
''')

md(r'''
## 5. Measurements

Percentiles 1 to 99 rather than minimum and maximum. Negative and zero counts show impossible or placeholder values.
''')

code(r'''
# percentiles of every measurement and score
numeric_distributions = pd.DataFrame([distribution(apd[c].astype("float64"), c) for c in
                                      MEASURE_COLUMNS + ["Apache3Score", "Apache2Score", "sofa_score_derived"]])
numeric_distributions.to_csv(OUT / "numeric_distributions.csv", index=False)
print(numeric_distributions.to_string(index=False))
''')

md(r'''
## 6. Trends by year of ICU admission

One row per calendar year of ICU admission. Mortality is among rows with a known outcome. The standardised mortality ratio (SMR) is observed hospital deaths divided by the sum of ANZROD risks, among admissions flagged `ANZRODIsSMR = 1` with a known hospital outcome. After-hours discharge is among patients discharged alive from ICU, from `AFTER_HOURS_START`:00 to `AFTER_HOURS_END - 1`:59.
''')

code(r'''
# yearly volume, case mix, outcomes and turnover measures
# blanks in a code count as "no" for these row flags
alive_discharge = ((apd["DIED_ICU"] == 0) & apd["ICUDisHour"].notna()).fillna(False).astype(bool)
after_hours = ((apd["ICUDisHour"] >= AFTER_HOURS_START) | (apd["ICUDisHour"] < AFTER_HOURS_END)).fillna(False).astype(bool)
smr_eligible = ((apd["ANZRODIsSMR"] == 1) & apd["DIED_HOSP"].notna() & apd["ANZRODRiskOfDeath"].notna()).fillna(False).astype(bool)


def year_row(g: pd.DataFrame) -> dict:
    """Summary measures for one year's admissions."""
    smr_rows = g[smr_eligible.loc[g.index]]
    los = g["ICU_HRS"].dropna()
    delay = g["DISCHARGE_DELAY_HRS"].dropna()
    return {
        "admissions": suppress(len(g)),
        "sites": g["DSITEID"].nunique(),
        "age_median": round(g["AGE"].median(), 1),
        "pct_male": pct(g["SEX"] == "M", g["SEX"].notna()),
        "pct_elective": pct(g["ELECT"] == 1, g["ELECT"].notna()),
        "pct_ventilated": pct(g["VENTILATED"] == 1, g["VENTILATED"].notna()),
        "pct_readmitted": pct(g["READMITTED"] == 1, g["READMITTED"].notna()),
        "icu_mortality_pct": pct(g["DIED_ICU"] == 1, g["DIED_ICU"].notna()),
        "hosp_mortality_pct": pct(g["DIED_HOSP"] == 1, g["DIED_HOSP"].notna()),
        "anzrod_mean_pct": round(100 * smr_rows["ANZRODRiskOfDeath"].mean(), 2),
        "smr_n": suppress(len(smr_rows)),
        "smr": round(smr_rows["DIED_HOSP"].sum() / smr_rows["ANZRODRiskOfDeath"].sum(), 3),
        "icu_los_hrs_median": round(los.median(), 1),
        "icu_los_hrs_p25": round(los.quantile(0.25), 1),
        "icu_los_hrs_p75": round(los.quantile(0.75), 1),
        "pct_discharge_delay_recorded": pct(g["DISCHARGE_DELAY_HRS"].notna(), alive_discharge.loc[g.index]),
        "discharge_delay_hrs_median": round(delay.median(), 1),
        "discharge_delay_hrs_p75": round(delay.quantile(0.75), 1),
        "pct_after_hours_discharge": pct(after_hours.loc[g.index], alive_discharge.loc[g.index]),
    }


by_year = pd.DataFrame({year: year_row(g) for year, g in apd.groupby("IcuAdmitYYYY")}).T.rename_axis("year")
by_year.to_csv(OUT / "by_year.csv")
print(by_year.to_string())
''')

md(r'''
## 7. Sites

How admissions spread across sites in each year, without naming or showing any one site: the number of contributing sites, and the quartiles of admissions per site.
''')

code(r'''
# admissions per site in each year, summarised across sites
per_site_year = apd.groupby(["IcuAdmitYYYY", "DSITEID"]).size()
sites_by_year = per_site_year.groupby(level=0).agg(
    sites="size",
    admissions_per_site_p25=lambda x: x.quantile(0.25),
    admissions_per_site_median="median",
    admissions_per_site_p75=lambda x: x.quantile(0.75),
    sites_under_100_admissions=lambda x: int((x < 100).sum()),
).rename_axis("year")
sites_by_year["sites_under_100_admissions"] = sites_by_year["sites_under_100_admissions"].map(suppress)
sites_by_year.to_csv(OUT / "sites_by_year.csv")
print("Sites in the extract:", apd["DSITEID"].nunique(), "| sites with one year of data only:",
      suppress((per_site_year.groupby(level=1).size() == 1).sum()))
print(sites_by_year.to_string())
del per_site_year
''')

md(r'''
## 8. Timing of ICU admissions and discharges

Admissions by hour and weekday, and discharges by hour and weekday among patients discharged alive. Hour 0 is midnight to 00:59. Weekday codes are shown as supplied.
''')

code(r'''
# counts by hour and weekday
timing = pd.concat([
    count_share(apd["ICUAdmitHour"], "admission_hour"),
    count_share(apd.loc[alive_discharge, "ICUDisHour"], "alive_discharge_hour"),
    count_share(apd["ICUAdmitweekday"], "admission_weekday"),
    count_share(apd.loc[alive_discharge, "ICUDisweekday"], "alive_discharge_weekday"),
], ignore_index=True)
timing.to_csv(OUT / "discharge_timing.csv", index=False)
print("Rows written:", len(timing))
''')

md(r'''
## 9. Figures

Working figures at 150 dpi: admissions per year, hospital mortality and SMR per year, and the hour of discharge from ICU for patients discharged alive.
''')

code(r'''
# three working figures
by_year_plot = by_year.apply(pd.to_numeric, errors="coerce")

fig, ax = plt.subplots(figsize=(7, 3.5), facecolor="white")
ax.bar(by_year_plot.index.astype(int), by_year_plot["admissions"], color="#4C72B0")
ax.set_xlabel("Year of ICU admission")
ax.set_ylabel("Admissions")
style_axes(ax)
fig.savefig(OUT / "admissions_by_year.png", dpi=150, bbox_inches="tight")
plt.close(fig)

fig, ax = plt.subplots(figsize=(7, 3.5), facecolor="white")
ax.plot(by_year_plot.index.astype(int), by_year_plot["hosp_mortality_pct"], marker="o", label="Hospital mortality (%)")
ax.plot(by_year_plot.index.astype(int), by_year_plot["anzrod_mean_pct"], marker="o", label="Mean ANZROD risk (%)")
ax2 = ax.twinx()
ax2.plot(by_year_plot.index.astype(int), by_year_plot["smr"], marker="s", color="#555555", label="SMR")
ax2.set_ylabel("SMR")
ax.set_xlabel("Year of ICU admission")
ax.set_ylabel("%")
ax.legend(loc="upper left", frameon=False)
ax2.legend(loc="upper right", frameon=False)
ax.spines["top"].set_visible(False)
ax2.spines["top"].set_visible(False)
fig.savefig(OUT / "mortality_by_year.png", dpi=150, bbox_inches="tight")
plt.close(fig)

hours = apd.loc[alive_discharge, "ICUDisHour"].value_counts().sort_index()
fig, ax = plt.subplots(figsize=(7, 3.5), facecolor="white")
colours = ["#C44E52" if (h >= AFTER_HOURS_START or h < AFTER_HOURS_END) else "#4C72B0" for h in hours.index]
ax.bar(hours.index.astype(int), 100 * hours / hours.sum(), color=colours)
ax.set_xlabel("Hour of ICU discharge (alive); red = after hours")
ax.set_ylabel("% of discharges")
style_axes(ax)
fig.savefig(OUT / "discharge_hour.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("Figures:", ", ".join(p.name for p in sorted(OUT.glob("*.png"))))
''')

md(r'''
## Save

Every table was saved in the cell that made it. This lists what is in the output folder.
''')

code(r'''
# list the output folder
for p in sorted(OUT.iterdir()):
    print(p.name, "|", f"{p.stat().st_size:,} bytes")
''')

if __name__ == "__main__":
    print(write_notebook("2 Executive summary", cells))
