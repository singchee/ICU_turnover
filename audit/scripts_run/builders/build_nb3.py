from nbtools import write_notebook

cells = []
md = lambda s: cells.append(("md", s))
code = lambda s: cells.append(("code", s))

md(r'''
# 3 Efficiency cohort

Builds the cohort for the efficiency question (`docs/analysis_plan.md`, agreed 5 Dec 2026): is a patient's ICU stay shorter than their risk-adjusted expected stay (ICU LOS − RALOS) associated with death in hospital or ICU readmission after discharge from ICU? It applies the exclusions one at a time, saves the row-level cohort to the data folder for notebook 4, and writes the aggregates needed to fix the exposure bands before any model is fitted: RALOS units and availability, the distribution of LOS − RALOS, and crude outcomes by decile. **Exploratory** at this stage.

- **Reads:** `2416_APD.csv` (data folder); `file_summary.csv` (from notebook 1)
- **Writes:** `efficiency_cohort.parquet` (data folder, row-level); in `Output/Efficiency_Cohort`: `funnel.csv`, `checks.csv`, `ralos_by_year.csv`, `distributions.csv`, `outcome_by_decile.csv`, `subgroups.csv`, `admission_group_by_year.csv`, `sites.csv`

Hospital, site and patient values are never printed or drawn. Counts below 5 are written as `<5`. Patient identifiers are not read.
''')

code(r'''
# Libraries and the shared paths and study-design numbers (settings.py); versions printed so a rerun can be matched
%load_ext autotime
import numpy as np
import pandas as pd

from settings import *

print("pandas", pd.__version__, "| numpy", np.__version__)

structure_dir = OUTPUT_DIR / "File_Structure"
if not (structure_dir / "file_summary.csv").is_file():
    raise ValueError("Output/File_Structure/file_summary.csv is missing: run notebook 1 first")
expected_records = int(pd.read_csv(structure_dir / "file_summary.csv", index_col="item")["value"]["records_parsed"])

OUT = OUTPUT_DIR / "Efficiency_Cohort"
OUT.mkdir(parents=True, exist_ok=True)
DERIVED_DIR.mkdir(parents=True, exist_ok=True)
''')

md(r'''
## 1. Load the columns

Only the columns the cohort, exposure, outcomes and adjustment need. `DSITEID` is kept for the unit fixed effect in notebook 4 and is never shown here.
''')

code(r'''
# read the selected columns; codes as whole numbers allowing blanks
CODE_COLUMNS = ["IcuAdmitYYYY", "AdmEpisode", "READMITTED", "TREAT_LMT", "ANZRODIsSMR", "ICU_OUTCM", "DIED_ICU",
                "DIED_HOSP", "CARETYPE", "ELECT_SURG", "ELECT", "PLAN_ICU"]
MEASURE_COLUMNS = ["AGE", "ICU_HRS", "RALOS", "ANZRODRiskOfDeath", "HOSP_HRS"]
wanted = ["DSITEID"] + CODE_COLUMNS + MEASURE_COLUMNS
if set(wanted) & set(IDENTIFIER_COLUMNS):
    raise ValueError("an identifier column is in the read list: remove it")

dtypes = {c: "float64" for c in CODE_COLUMNS + MEASURE_COLUMNS} | {"DSITEID": "string"}
apd = pd.read_csv(APD_FILE, encoding="utf-8-sig", usecols=wanted, dtype=dtypes, engine="pyarrow")
for c in CODE_COLUMNS:
    apd[c] = apd[c].astype("Int64")
print("Records read:", f"{len(apd):,}", f"(should be {expected_records:,})")
if len(apd) != expected_records:
    raise ValueError("record count differs from notebook 1: rerun notebook 1, then this one")
''')

md(r'''
## 2. Helpers

Counts written to `Output/` pass through `suppress`. Percentiles replace minimum and maximum.
''')

code(r'''
# small-cell rule and summary helpers
def suppress(n):
    """Count as written to Output/: '<5' for 1 to SMALL_CELL - 1."""
    n = int(n)
    return f"<{SMALL_CELL}" if 0 < n < SMALL_CELL else n


def distribution(s: pd.Series, name: str) -> dict:
    """Missingness, mean and percentiles of one measurement."""
    x = s.dropna()
    q = x.quantile([0.01, 0.05, 0.10, 0.25, 0.5, 0.75, 0.90, 0.95, 0.99])
    return {"measure": name, "n": suppress(len(x)), "pct_missing": round(100 * s.isna().mean(), 2),
            "mean": round(x.mean(), 3), **{f"p{int(round(p * 100))}": round(v, 3) for p, v in q.items()},
            "n_negative": suppress((x < 0).sum()), "n_zero": suppress((x == 0).sum())}


def rate(flag: pd.Series) -> float:
    """% of rows flagged, ignoring blanks; blank if fewer than SMALL_CELL rows."""
    f = flag.dropna()
    return round(100 * f.mean(), 2) if len(f) >= SMALL_CELL else np.nan
''')

md(r'''
## 3. Checks on the fields the definitions rely on

The readmission outcome assumes `READMITTED = 1` marks the readmission episodes themselves (`AdmEpisode` 2 or more), so that `AdmEpisode = 1` marks an index admission that was later readmitted. The counts must agree. RALOS units are judged by comparing its percentiles with `ICU_HRS` (hours).
''')

code(r'''
# consistency of READMITTED with AdmEpisode, and RALOS against ICU hours
checks = pd.DataFrame([
    {"check": "READMITTED = 1", "n": suppress((apd["READMITTED"] == 1).sum())},
    {"check": "AdmEpisode >= 2 (should equal the row above)", "n": suppress((apd["AdmEpisode"] >= 2).sum())},
    {"check": "READMITTED = 1 but AdmEpisode < 2 (should be 0)", "n": suppress(((apd["READMITTED"] == 1) & (apd["AdmEpisode"] < 2)).sum())},
    {"check": "AdmEpisode = 1 (first of several episodes)", "n": suppress((apd["AdmEpisode"] == 1).sum())},
    {"check": "ICU_OUTCM = 2 but DIED_HOSP not 1 (should be 0)", "n": suppress(((apd["ICU_OUTCM"] == 2) & (apd["DIED_HOSP"] != 1)).sum())},
    {"check": "ELECT_SURG and ELECT disagree", "n": suppress((apd["ELECT_SURG"] != apd["ELECT"]).sum())},
    {"check": "RALOS missing", "n": suppress(apd["RALOS"].isna().sum())},
    {"check": "RALOS zero or negative", "n": suppress((apd["RALOS"] <= 0).sum())},
])
checks.to_csv(OUT / "checks.csv", index=False)
print(checks.to_string(index=False))

# availability and calibration of RALOS by year: observed / expected ICU hours (if RALOS is in hours this is near 1)
ralos_by_year = apd.groupby("IcuAdmitYYYY").apply(lambda g: pd.Series({
    "admissions": suppress(len(g)),
    "pct_ralos_missing": round(100 * g["RALOS"].isna().mean(), 2),
    "icu_hrs_median": round(g["ICU_HRS"].median(), 2),
    "ralos_median": round(g["RALOS"].median(), 3),
    "ratio_sum_icu_hrs_to_sum_ralos": round(g.loc[g["RALOS"].notna(), "ICU_HRS"].sum() / g["RALOS"].sum(), 3),
    "spearman_icu_hrs_ralos": round(g[["ICU_HRS", "RALOS"]].corr(method="spearman").iloc[0, 1], 3),
}), include_groups=False).rename_axis("year")
ralos_by_year.to_csv(OUT / "ralos_by_year.csv")
print(ralos_by_year.to_string())
''')

md(r'''
## 4. Cohort: exclusions one at a time

In the order of `docs/analysis_plan.md`. Each step's removed and remaining rows go into the funnel.
''')

code(r'''
# apply each exclusion in turn and count it
steps = [
    ("Age 16 or over", lambda d: d["AGE"] >= ADULT_AGE),
    ("Index ICU admission (AdmEpisode 0 or 1)", lambda d: d["AdmEpisode"].isin(INDEX_EPISODES)),
    ("Not palliative care or organ donation (TREAT_LMT not 3 or 4)", lambda d: ~d["TREAT_LMT"].isin(EXCLUDE_TREAT_LMT)),
    ("ANZROD available and SMR-eligible", lambda d: (d["ANZRODIsSMR"] == 1) & d["ANZRODRiskOfDeath"].notna()),
    ("RALOS and ICU hours available", lambda d: d["RALOS"].notna() & d["ICU_HRS"].notna() & (d["RALOS"] > 0)),
    ("Discharged alive from ICU to the ward (ICU_OUTCM 3)", lambda d: d["ICU_OUTCM"] == ICU_OUTCM_SURVIVED),
    ("Hospital outcome known", lambda d: d["DIED_HOSP"].notna()),
]
cohort = apd
funnel = [{"step": "All records in extract 2416", "removed": 0, "remaining": len(cohort)}]
for label, rule in steps:
    keep = rule(cohort).fillna(False).astype(bool)
    funnel.append({"step": label, "removed": int((~keep).sum()), "remaining": int(keep.sum())})
    cohort = cohort[keep]
funnel = pd.DataFrame(funnel)
funnel_out = funnel.assign(removed=funnel["removed"].map(suppress), remaining=funnel["remaining"].map(suppress))
funnel_out.to_csv(OUT / "funnel.csv", index=False)
print(funnel_out.to_string(index=False))
print("Cohort rows:", f"{len(cohort):,}", "| sites:", cohort["DSITEID"].nunique())
''')

md(r'''
## 5. Exposure and outcomes

Efficiency gain = `ICU_HRS − RALOS`, in the units RALOS is supplied in (checked in section 3). Negative means a stay shorter than expected. Post-ICU death = `DIED_HOSP = 1` among patients discharged alive to the ward. ICU readmission = `AdmEpisode = 1`. Severity = logit of ANZROD, with risks clipped to `ANZROD_CLIP`.
''')

code(r'''
# derived columns for notebook 4
cohort = cohort.copy()
cohort["excess_los"] = cohort["ICU_HRS"] - cohort["RALOS"]
cohort["post_icu_death"] = (cohort["DIED_HOSP"] == 1).astype(int)
cohort["icu_readmission"] = (cohort["AdmEpisode"] == 1).astype(int)
p = cohort["ANZRODRiskOfDeath"].clip(ANZROD_CLIP, 1 - ANZROD_CLIP)
cohort["anzrod_logit"] = np.log(p / (1 - p))
# elective = planned ICU admission after elective surgery (ELECT_SURG 1 and PLAN_ICU 1), the definition the team uses;
# emergency = any admission not after elective surgery or not planned; unclear = elective surgery with PLAN_ICU blank
elective = (cohort["ELECT_SURG"] == 1) & (cohort["PLAN_ICU"] == 1)
emergency = (cohort["ELECT_SURG"] == 0) | (cohort["PLAN_ICU"] == 0)
cohort["admission_group"] = np.select([elective.fillna(False).astype(bool), emergency.fillna(False).astype(bool)],
                                      ["elective", "emergency"], default="unclear")
cohort["elective_surgery"] = cohort["ELECT_SURG"]

distributions = pd.DataFrame([distribution(cohort[c].astype("float64"), c) for c in
                              ["ICU_HRS", "RALOS", "excess_los", "ANZRODRiskOfDeath", "anzrod_logit", "AGE"]])
distributions.to_csv(OUT / "distributions.csv", index=False)
print(distributions.to_string(index=False))
print("Post-ICU death %:", rate(cohort["post_icu_death"]), "| ICU readmission %:", rate(cohort["icu_readmission"]))
print("Admission group:", cohort["admission_group"].value_counts().map(suppress).to_dict())
''')

md(r'''
## 6. Crude outcomes by decile of efficiency gain

Decile cut-points are aggregates of many patients. Crude rates show the shape (straight, J or U) the model must allow for.
''')

code(r'''
# crude outcome rates and case mix in each decile of LOS - RALOS
cohort["excess_decile"] = pd.qcut(cohort["excess_los"], 10, labels=False, duplicates="drop") + 1
by_decile = cohort.groupby("excess_decile").apply(lambda g: pd.Series({
    "n": suppress(len(g)),
    "excess_los_p10": round(g["excess_los"].quantile(0.10), 2),
    "excess_los_median": round(g["excess_los"].median(), 2),
    "excess_los_p90": round(g["excess_los"].quantile(0.90), 2),
    "icu_hrs_median": round(g["ICU_HRS"].median(), 1),
    "ralos_median": round(g["RALOS"].median(), 2),
    "anzrod_mean_pct": round(100 * g["ANZRODRiskOfDeath"].mean(), 2),
    "pct_elective": rate((g["admission_group"] == "elective").astype(float)),
    "post_icu_death_pct": rate(g["post_icu_death"]),
    "icu_readmission_pct": rate(g["icu_readmission"]),
}), include_groups=False)
by_decile.to_csv(OUT / "outcome_by_decile.csv")
print(by_decile.to_string())
''')

md(r'''
## 7. Subgroups and sites

Elective (planned ICU admission after elective surgery) vs emergency, the admissions left unclear by year (PLAN_ICU began in 2016), and how cohort admissions spread across sites (never one site at a time).
''')

code(r'''
# subgroup sizes and outcomes; spread of cohort admissions across sites
subgroups = cohort.groupby("admission_group").apply(lambda g: pd.Series({
    "n": suppress(len(g)),
    "excess_los_median": round(g["excess_los"].median(), 2),
    "excess_los_p25": round(g["excess_los"].quantile(0.25), 2),
    "excess_los_p75": round(g["excess_los"].quantile(0.75), 2),
    "anzrod_mean_pct": round(100 * g["ANZRODRiskOfDeath"].mean(), 2),
    "post_icu_death_pct": rate(g["post_icu_death"]),
    "icu_readmission_pct": rate(g["icu_readmission"]),
}), include_groups=False)
subgroups.to_csv(OUT / "subgroups.csv")
print(subgroups.to_string())

# admission group by year: shows whether 'unclear' is confined to the years before PLAN_ICU was collected
group_by_year = pd.crosstab(cohort["IcuAdmitYYYY"], cohort["admission_group"]).map(suppress).rename_axis("year")
group_by_year.to_csv(OUT / "admission_group_by_year.csv")
print(group_by_year.to_string())

per_site = cohort.groupby("DSITEID").agg(n=("post_icu_death", "size"), deaths=("post_icu_death", "sum"))
sites = pd.Series({
    "sites": len(per_site),
    "admissions_per_site_p10": per_site["n"].quantile(0.10),
    "admissions_per_site_median": per_site["n"].median(),
    "admissions_per_site_p90": per_site["n"].quantile(0.90),
    "sites_with_no_post_icu_death": suppress((per_site["deaths"] == 0).sum()),
    "sites_under_100_admissions": suppress((per_site["n"] < 100).sum()),
}, name="value").rename_axis("item")
sites.to_csv(OUT / "sites.csv")
print(sites.to_string())
''')

md(r'''
## Save

The row-level cohort goes to the data folder for notebook 4; it is never written to `Output/`.
''')

code(r'''
# row-level cohort to the data folder only
keep_columns = ["DSITEID", "IcuAdmitYYYY", "CARETYPE", "admission_group", "elective_surgery", "PLAN_ICU", "ICU_HRS", "RALOS", "excess_los",
                "anzrod_logit", "post_icu_death", "icu_readmission"]
cohort[keep_columns].to_parquet(DERIVED_DIR / "efficiency_cohort.parquet", index=False)
print("Cohort saved to the data folder:", f"{len(cohort):,}", "rows |", len(keep_columns), "columns")
print("Output:", ", ".join(p.name for p in sorted(OUT.iterdir())))
''')

if __name__ == "__main__":
    print(write_notebook("3 Efficiency cohort", cells))
