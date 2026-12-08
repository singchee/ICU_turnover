# Shared paths and study-design numbers for the ICU_turnover notebooks.
# Every notebook loads this with `from settings import *`.
# After editing this file, restart the kernel: Python does not reload it.

import warnings
from pathlib import Path

# ---------------------------------------------------------------------------
# Data folder (OneDrive): the raw extract and every file that holds values
# from it. Never in git.
# ---------------------------------------------------------------------------
DATA_DIR_OPTIONS = [
    Path.home() / "OneDrive - nh.org.au" / "Research" / "ANZICS Data",  # Windows (checked 5 Dec 2026)
    Path.home() / "Library" / "CloudStorage" / "OneDrive-nh.org.au" / "Research" / "ANZICS Data",  # Mac (folder name not yet checked)
]
DATA_DIR = next((p for p in DATA_DIR_OPTIONS if p.exists()), DATA_DIR_OPTIONS[0])
if not DATA_DIR.exists():
    warnings.warn(f"No ANZICS data folder found; tried: {[str(p) for p in DATA_DIR_OPTIONS]}")

APD_FILE = DATA_DIR / "2416_APD.csv"  # ANZICS CORE Adult Patient Database extract, request 2416 (file dated 4 Dec 2026)
DERIVED_DIR = DATA_DIR / "ICU_turnover derived"  # notebook files that hold values from the data (ranges, levels, row-level tables)

# ---------------------------------------------------------------------------
# Results folder (OneDrive, secure storage, never in git): aggregate tables and figures, one subfolder per
# notebook, plus the audit trail. Moved out of the repo at the user's request (5 Dec 2026)
# ---------------------------------------------------------------------------
RESULTS_DIR_OPTIONS = [
    Path.home() / "OneDrive - nh.org.au" / "Research" / "ICU Efficiency Outcomes Outputs",  # Windows (folder renamed from "ICU Efficiency Outcomes"; found 9 Dec 2026)
    Path.home() / "OneDrive - nh.org.au" / "Research" / "ICU Efficiency Outcomes",  # Windows, name before the rename (created 5 Dec 2026)
    Path.home() / "Library" / "CloudStorage" / "OneDrive-nh.org.au" / "Research" / "ICU Efficiency Outcomes",  # Mac (folder name not yet checked)
]
RESULTS_DIR = next((p for p in RESULTS_DIR_OPTIONS if p.exists()), RESULTS_DIR_OPTIONS[0])
if not RESULTS_DIR.exists():
    warnings.warn(f"No results folder found; tried: {[str(p) for p in RESULTS_DIR_OPTIONS]}")
OUTPUT_DIR = RESULTS_DIR / "Output"  # aggregates only: counts under SMALL_CELL suppressed, no single-patient values, no per-site rows
AUDIT_DIR = RESULTS_DIR / "audit"  # built from the Claude Code session transcripts

# ---------------------------------------------------------------------------
# Privacy rules for anything written to Output/
# ---------------------------------------------------------------------------
SMALL_CELL = 5  # counts below this are written as "<5"; usual registry small-cell rule, to be checked against the ANZICS CORE data agreement (set 5 Dec 2026)

# ---------------------------------------------------------------------------
# 1 File structure check
# ---------------------------------------------------------------------------
MAX_ROWS = 0  # 0 = whole file; e.g. 50_000 for a quick trial (stops at the end of a parser block)
RUN_RAW_SCAN = True  # byte-level pass; False skips it for a quick trial
BLOCK_MB = 32  # parser block size; 32 MB keeps memory low on a 2 GB file
CHUNK_MB = 64  # raw-scan read size
DISTINCT_CAP = 5000  # stop counting distinct values above this, so identifier columns do not fill memory
SHOW_LEVELS = 0  # >0 writes the values of columns with at most this many levels to the data folder only

# ---------------------------------------------------------------------------
# 2 Executive summary
# ---------------------------------------------------------------------------
SEED = 42  # fixed for any resampling
ADULT_AGE = 16  # APD is an adult database; younger patients are counted as a data check, not removed (5 Dec 2026)
AFTER_HOURS_START = 18  # ICU discharge from 18:00 ...
AFTER_HOURS_END = 6  # ... to 05:59 counts as after hours; ANZICS CORE annual report definition, to be confirmed against the source (5 Dec 2026)

# ---------------------------------------------------------------------------
# 3 Efficiency cohort and 4 Efficiency model (docs/analysis_plan.md, agreed 5 Dec 2026)
# ---------------------------------------------------------------------------
INDEX_EPISODES = [0, 1]  # AdmEpisode 0 = only ICU episode, 1 = first of several; readmissions excluded as in the ANZROD SMR
EXCLUDE_TREAT_LMT = [3, 4]  # palliative care, potential organ donation: excluded from the ANZROD SMR (2024 CORE Report technical notes)
ICU_OUTCM_SURVIVED = 3  # "Survived ICU", discharged to the ward (APD Data Dictionary v7 p.65); 5 and 6 are transfers out
ANZROD_CLIP = 1e-6  # ANZROD risks are clipped to [1e-6, 1 - 1e-6] before the logit, so risks of exactly 0 stay finite
RALOS_BANDS = [0, 0.5, 0.8, 1.25, 2, float("inf")]  # RALOS = observed / predicted ICU stay (CORE Portal v6.4 p.11); cut-points symmetric on the log scale around 1 (0.8 = 1/1.25, 0.5 = 1/2); fixed 5 Dec 2026 before any model was fitted
RALOS_LABELS = ["<0.5", "0.5-0.8", "0.8-1.25", "1.25-2", ">=2"]
RALOS_REFERENCE = "0.8-1.25"  # stay within 25% of predicted
EXCESS_HOURS_BANDS = [-float("inf"), -24, -6, 6, 24, float("inf")]  # observed - predicted ICU hours (secondary exposure); a day and a shift either side of predicted; fixed 5 Dec 2026
EXCESS_HOURS_LABELS = ["<=-24h", "-24 to -6h", "-6 to 6h", "6 to 24h", ">24h"]
EXCESS_HOURS_REFERENCE = "-6 to 6h"
# R for the random-intercept sensitivity model in notebook 4 (lme4::glmer, as in the ANZICS SES and post-COVID mortality papers)
RSCRIPT_OPTIONS = sorted(Path("C:/Program Files/R").glob("R-*/bin/Rscript.exe"))[-1:] + [
    Path("/usr/local/bin/Rscript"),  # Mac, CRAN installer
    Path("/opt/homebrew/bin/Rscript"),  # Mac, Homebrew
]  # Windows: newest R under Program Files (R 4.6.2 installed 5 Dec 2026, with lme4 2.1.0, arrow, jsonlite)
RSCRIPT = next((p for p in RSCRIPT_OPTIONS if p.exists()), None)
GLMER_NAGQ = 0  # as in the ANZICS COVID paper script (github.com/singchee/ANZICS_COVID, "2 Mixed effect regression & Plots"): fixed effects estimated in the PIRLS step, much faster on 2.2 M rows; was 1 (Laplace) until 9 Dec 2026

# 5 Efficiency dose-response (added 5 Dec 2026 at the user's request, after the primary results were seen: exploratory)
# 0.5 to 2 in steps of 0.1 below 1, mirrored on the log scale above 1 (1/0.9 = 1.11 ... 1/0.6 = 1.67); tails split at 0.25, 1/3, 0.4 and their
# mirrors 2.5, 3, 4, because one open "<0.5" band (13% of the cohort) and one ">=2" band (19%) left big gaps on the figure (5 Dec 2026)
RALOS_FINE_BANDS = [0, 0.25, 1 / 3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1 / 0.9, 1 / 0.8, 1 / 0.7, 1 / 0.6, 2, 2.5, 3, 4, float("inf")]
RALOS_FINE_LABELS = ["<0.25", "0.25-0.33", "0.33-0.4", "0.4-0.5", "0.5-0.6", "0.6-0.7", "0.7-0.8", "0.8-0.9", "0.9-1.11",
                     "1.11-1.25", "1.25-1.43", "1.43-1.67", "1.67-2", "2-2.5", "2.5-3", "3-4", ">=4"]
RALOS_FINE_REFERENCE = "0.9-1.11"  # stay within about 10% of predicted
SPLINE_KNOT_PERCENTILES = [5, 27.5, 50, 72.5, 95]  # restricted cubic spline of log2(RALOS), 5 knots at Harrell's default percentiles (Regression Modeling Strategies, 2nd ed., s2.4.6)
SPLINE_RANGE_PERCENTILES = [1, 99]  # the curve is drawn only between these RALOS percentiles, where data are dense
SPLINE_SENSITIVITY_MIN_RALOS = 0.25  # sensitivity: spline refitted without RALOS < 0.25 (the bottom fine band), same knots; added 9 Dec 2026 at the user's request after seeing the left end of the planned-elective death curve (post hoc)
SUBGROUP_FROM_YEAR = 2017  # planned elective surgery vs emergency needs PLAN_ICU, recorded from 2016; 'unclear' under 2% from 2017 (notebook 3, 5 Dec 2026); the elective-surgery subgroup (ELECT_SURG alone) uses every year. Both are defined in fixed_effects_logit.subgroups()
SITE_CLASSIFICATION_FILE =DATA_DIR / "site_classification.csv"  # optional DSITEID -> HospitalClassification; not in extract 2416 (checked 5 Dec 2026)

# identifiers that the executive summary never reads: PatientID, and DSLK581 (statistical linkage key built from name and date of birth)
IDENTIFIER_COLUMNS = ["PatientID", "DSLK581"]
