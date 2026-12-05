from nbtools import write_notebook

cells = []
md = lambda s: cells.append(("md", s))
code = lambda s: cells.append(("code", s))

md(r'''
# 4 Efficiency and outcome

Fits the models in `docs/analysis_plan.md` (agreed and revised 5 Dec 2026): is ICU efficiency gain, meaning a stay shorter than the risk-adjusted predicted stay, associated with death in hospital or ICU readmission after discharge alive to the ward? The exposure is the RALOS ratio (observed / predicted ICU stay) in bands (primary), and observed − predicted ICU hours in bands (secondary). Models adjust for the logit of ANZROD, care type and year, with the ICU unit as a fixed effect, which also absorbs ICU type. Standard errors are clustered by site. The prespecified subgroup is elective vs emergency (2017 onward).

- **Reads:** `efficiency_cohort.parquet` (data folder, from notebook 3)
- **Writes:** in `Output/Efficiency_Model`: `crude_by_band.csv`, `model_info.csv`, `odds_ratios.csv`, `interaction_tests.csv`, `odds_ratios.png`

Hospital, site and patient values are never printed or drawn. Unit fixed-effect coefficients are never written, because each describes one site. Counts below 5 are written as `<5`.
''')

code(r'''
# Libraries and the shared paths and study-design numbers (settings.py); versions printed so a rerun can be matched
%load_ext autotime
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels
import statsmodels.api as sm

from settings import *

print("pandas", pd.__version__, "| numpy", np.__version__, "| statsmodels", statsmodels.__version__)

cohort_file = DERIVED_DIR / "efficiency_cohort.parquet"
if not cohort_file.is_file():
    raise ValueError("efficiency_cohort.parquet is missing from the data folder: run notebook 3 first")
OUT = OUTPUT_DIR / "Efficiency_Model"
OUT.mkdir(parents=True, exist_ok=True)
''')

md(r'''
## 1. Load the cohort and make the exposures

RALOS is the observed / predicted ICU stay, so predicted hours = `ICU_HRS / RALOS`. Both exposures are cut at the bands fixed in `settings.py` before any model was fitted.
''')

code(r'''
# cohort from notebook 3; exposure bands; elective vs emergency
cohort = pd.read_parquet(cohort_file)
cohort["predicted_hrs"] = cohort["ICU_HRS"] / cohort["RALOS"]
cohort["excess_hrs"] = cohort["ICU_HRS"] - cohort["predicted_hrs"]
cohort["log2_ralos"] = np.log2(cohort["RALOS"])
cohort["ralos_band"] = pd.cut(cohort["RALOS"], RALOS_BANDS, labels=RALOS_LABELS, right=False)
cohort["hours_band"] = pd.cut(cohort["excess_hrs"], EXCESS_HOURS_BANDS, labels=EXCESS_HOURS_LABELS, right=False)
cohort["site_code"] = cohort["DSITEID"].astype("category").cat.codes
cohort["caretype"] = cohort["CARETYPE"].astype("Int64").astype("string").fillna("missing")

print("Rows:", f"{len(cohort):,}", "| sites:", cohort["site_code"].nunique())
print("RALOS band blank (should be 0):", int(cohort["ralos_band"].isna().sum()),
      "| hours band blank (should be 0):", int(cohort["hours_band"].isna().sum()))
print("Predicted hours, median (should be near the 42 h median ICU stay or a little below):",
      round(cohort["predicted_hrs"].median(), 1))
''')

md(r'''
## 2. Crude outcomes by band

Counts, events and rates for each band of each exposure, overall and by admission group, before any adjustment.
''')

code(r'''
# crude rates per band
def suppress(n):
    """Count as written to Output/: '<5' for 1 to SMALL_CELL - 1."""
    n = int(n)
    return f"<{SMALL_CELL}" if 0 < n < SMALL_CELL else n


rows = []
for exposure in ["ralos_band", "hours_band"]:
    for group, d in [("all", cohort), ("elective 2017+", cohort[(cohort["admission_group"] == "elective") & (cohort["IcuAdmitYYYY"] >= SUBGROUP_FROM_YEAR)]),
                     ("emergency 2017+", cohort[(cohort["admission_group"] == "emergency") & (cohort["IcuAdmitYYYY"] >= SUBGROUP_FROM_YEAR)])]:
        for band, g in d.groupby(exposure, observed=False):
            rows.append({"exposure": exposure, "group": group, "band": band, "n": len(g),
                         "post_icu_deaths": int(g["post_icu_death"].sum()), "readmissions": int(g["icu_readmission"].sum()),
                         "median_icu_hrs": round(g["ICU_HRS"].median(), 1), "median_predicted_hrs": round(g["predicted_hrs"].median(), 1),
                         "mean_anzrod_logit": round(g["anzrod_logit"].mean(), 2)})
crude = pd.DataFrame(rows)
crude["post_icu_death_pct"] = (100 * crude["post_icu_deaths"] / crude["n"]).round(2)
crude["readmission_pct"] = (100 * crude["readmissions"] / crude["n"]).round(2)
for c in ["post_icu_deaths", "readmissions"]:
    small = (crude[c] > 0) & (crude[c] < SMALL_CELL)
    crude.loc[small, c.replace("post_icu_deaths", "post_icu_death_pct").replace("readmissions", "readmission_pct")] = np.nan
for c in ["n", "post_icu_deaths", "readmissions"]:
    crude[c] = crude[c].map(suppress)
crude.to_csv(OUT / "crude_by_band.csv", index=False)
print(crude.to_string(index=False))
''')

md(r'''
## 3. Model

Logistic regression with the exposure, `anzrod_logit`, care type, year and ICU unit as fixed effects, with standard errors clustered by site. It is fitted by Newton-Raphson with step-halving (a step that would lower the log-likelihood is halved), written out here, because the statsmodels GLM solver ran out of memory on 2.2 million rows × about 237 columns (5 Dec 2026). The clustered (sandwich) variance uses the same small-sample correction as statsmodels. A unit with no event (or only events) for an outcome has no finite fixed effect, so its rows are dropped for that outcome and counted in `model_info.csv`. Only exposure and severity terms are written out; the unit coefficients describe single sites and are never saved.
''')

code(r'''
# Newton-Raphson logistic fit with site-clustered (sandwich) errors; built in chunks so 2 million rows fit in memory
from scipy import sparse
from scipy.stats import chi2, norm


def newton_logit(X: np.ndarray, y: np.ndarray, groups: np.ndarray, max_iter: int = 50, tol: float = 1e-8, chunk: int = 250_000) -> dict:
    # Fisher scoring for the logistic model, summed over row chunks; a step that lowers the log-likelihood is halved
    n, k = X.shape

    def mean_of(eta):
        return 1 / (1 + np.exp(-np.clip(eta, -30, 30)))  # clipped so no weight underflows to exactly zero

    def loglik(beta):
        total = 0.0
        for s in range(0, n, chunk):
            mu = mean_of(X[s:s + chunk] @ beta)
            yc = y[s:s + chunk]
            total += float(np.sum(yc * np.log(mu) + (1 - yc) * np.log1p(-mu)))
        return total

    beta = np.zeros(k)
    beta[0] = np.log(y.mean() / (1 - y.mean()))
    current = loglik(beta)
    converged, halvings, trace = False, 0, []
    for iteration in range(max_iter):
        info = np.zeros((k, k))
        grad = np.zeros(k)
        for s in range(0, n, chunk):
            Xc = X[s:s + chunk]
            mu = mean_of(Xc @ beta)
            info += (Xc * (mu * (1 - mu))[:, None]).T @ Xc
            grad += Xc.T @ (y[s:s + chunk] - mu)
        try:
            step = np.linalg.solve(info, grad)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(info) @ grad
        # step-halving: never accept a step that lowers the log-likelihood
        for _ in range(30):
            candidate = loglik(beta + step)
            if candidate >= current - 1e-9:
                break
            step /= 2
            halvings += 1
        beta += step
        trace.append((iteration + 1, round(candidate, 3), float(np.max(np.abs(step)))))
        improvement, current = candidate - current, candidate
        if np.max(np.abs(step)) < tol or abs(improvement) < 1e-10:
            converged = True
            break
    bread = np.linalg.pinv(info)
    codes, g = np.unique(groups, return_inverse=True)
    site_scores = np.zeros((len(codes), k))
    for s in range(0, n, chunk):
        Xc = X[s:s + chunk]
        resid = y[s:s + chunk] - mean_of(Xc @ beta)
        onehot = sparse.csr_matrix((np.ones(len(Xc)), (g[s:s + chunk], np.arange(len(Xc)))), shape=(len(codes), len(Xc)))
        site_scores += onehot @ (Xc * resid[:, None])
    n_sites = len(codes)
    correction = (n_sites / (n_sites - 1)) * ((n - 1) / (n - k))  # the small-sample factor statsmodels uses for clustered errors
    cov = correction * bread @ (site_scores.T @ site_scores) @ bread
    return {"params": beta, "cov": cov, "converged": converged, "iterations": iteration + 1, "halvings": halvings, "trace": trace}


def fit_logit(d: pd.DataFrame, outcome: str, exposure: str, reference=None, interaction_with=None) -> tuple:
    # fixed-effects logistic model; returns the odds ratio table, model facts and the fit
    events = d.groupby("site_code")[outcome].agg(["sum", "size"])
    informative = events.index[(events["sum"] > 0) & (events["sum"] < events["size"])]
    d = d[d["site_code"].isin(informative)]
    if reference is None:
        expo = d[[exposure]].astype(float)
    else:
        expo = pd.get_dummies(d[exposure].astype(str), prefix=exposure, prefix_sep="=", dtype=float)
        expo = expo.drop(columns=f"{exposure}={reference}")
    parts = [pd.Series(1.0, index=d.index, name="const").to_frame(), expo, d[["anzrod_logit"]]]
    inter_columns = []
    if interaction_with is not None:
        z = d[interaction_with].astype(float)
        inter = expo.mul(z, axis=0).add_prefix(f"{interaction_with}*")
        inter_columns = list(inter.columns)
        parts += [z.to_frame(interaction_with), inter]
    parts += [pd.get_dummies(d["caretype"], prefix="caretype", drop_first=True, dtype=float),
              pd.get_dummies(d["IcuAdmitYYYY"].astype(int), prefix="year", drop_first=True, dtype=float),
              pd.get_dummies(d["site_code"], prefix="unit", drop_first=True, dtype=float)]
    design = pd.concat(parts, axis=1)
    names = list(design.columns)
    fit = newton_logit(design.to_numpy(dtype=np.float64), d[outcome].to_numpy(dtype=np.float64), d["site_code"].to_numpy())
    del design
    params = pd.Series(fit["params"], index=names)
    cov = pd.DataFrame(fit["cov"], index=names, columns=names)
    terms = list(expo.columns) + ["anzrod_logit"] + ([interaction_with] + inter_columns if interaction_with else [])
    se = np.sqrt(np.diag(cov.loc[terms, terms]))
    table = pd.DataFrame({"term": terms, "odds_ratio": np.exp(params[terms]).round(3),
                          "ci_low": np.exp(params[terms] - 1.959964 * se).round(3),
                          "ci_high": np.exp(params[terms] + 1.959964 * se).round(3),
                          "p_value": (2 * norm.sf(np.abs(params[terms] / se))).round(4)})
    facts = {"n": suppress(len(d)), "events": suppress(d[outcome].sum()), "sites": d["site_code"].nunique(),
             "sites_dropped_no_variation": len(events) - len(informative), "converged": fit["converged"],
             "iterations": fit["iterations"], "step_halvings": fit["halvings"], "parameters": len(names)}
    return table, facts, {"params": params, "cov": cov}, inter_columns


def wald_test(fit: dict, columns: list) -> tuple:
    # joint Wald test that the listed coefficients are all zero, using the clustered covariance
    b = fit["params"][columns].to_numpy()
    V = fit["cov"].loc[columns, columns].to_numpy()
    statistic = float(b @ np.linalg.solve(V, b))
    return statistic, float(chi2.sf(statistic, len(columns)))
''')

md(r'''
## 4. Main models

Both outcomes with each exposure: the primary RALOS bands, the secondary hours bands, and log2(RALOS) as a continuous sensitivity term.
''')

code(r'''
# main models: 2 outcomes x 3 exposure forms, all admission years
results, info = [], []
specs = [("ralos_band", RALOS_REFERENCE), ("hours_band", EXCESS_HOURS_REFERENCE), ("log2_ralos", None)]
for outcome in ["post_icu_death", "icu_readmission"]:
    for exposure, reference in specs:
        table, facts, _, _ = fit_logit(cohort, outcome, exposure, reference)
        results.append(table.assign(outcome=outcome, exposure=exposure, group="all"))
        info.append({"outcome": outcome, "exposure": exposure, "group": "all", **facts})
        print(outcome, "|", exposure, "|", facts)
''')

md(r'''
## 5. Subgroup: elective vs emergency, 2017 onward

The primary exposure (RALOS bands) is fitted in each admission group. An interaction model (band × elective) on the combined 2017+ rows tests whether the association differs between groups, using a Wald test on the interaction terms with site-clustered errors.
''')

code(r'''
# subgroup models and interaction tests
recent = cohort[(cohort["IcuAdmitYYYY"] >= SUBGROUP_FROM_YEAR) & cohort["admission_group"].isin(["elective", "emergency"])].copy()
recent["elective"] = (recent["admission_group"] == "elective").astype(int)
print("Subgroup rows:", f"{len(recent):,}", "| elective:", f"{recent['elective'].sum():,}",
      "| unclear rows left out:", suppress(((cohort["IcuAdmitYYYY"] >= SUBGROUP_FROM_YEAR) & (cohort["admission_group"] == "unclear")).sum()))
tests = []
for outcome in ["post_icu_death", "icu_readmission"]:
    for group in ["elective", "emergency"]:
        d = recent[recent["admission_group"] == group]
        table, facts, _, _ = fit_logit(d, outcome, "ralos_band", RALOS_REFERENCE)
        results.append(table.assign(outcome=outcome, exposure="ralos_band", group=f"{group} {SUBGROUP_FROM_YEAR}+"))
        info.append({"outcome": outcome, "exposure": "ralos_band", "group": f"{group} {SUBGROUP_FROM_YEAR}+", **facts})
        print(outcome, "|", group, "|", facts)
    _, facts, fit, inter_columns = fit_logit(recent, outcome, "ralos_band", RALOS_REFERENCE, interaction_with="elective")
    statistic, p_value = wald_test(fit, inter_columns)
    tests.append({"outcome": outcome, "test": "RALOS band x elective", "chi2": round(statistic, 2),
                  "df": len(inter_columns), "p_value": round(p_value, 4), "n": facts["n"]})
interaction_tests = pd.DataFrame(tests)
interaction_tests.to_csv(OUT / "interaction_tests.csv", index=False)
print(interaction_tests.to_string(index=False))
''')

md(r'''
## 6. ICU type (only if a site classification file is supplied)

Extract 2416 has no hospital classification. If `site_classification.csv` (`DSITEID`, `HospitalClassification`) is put in the data folder, this cell runs the primary model with ICU type in place of the unit fixed effect, as a GEE clustered by site. Otherwise it says so and moves on.
''')

code(r'''
# optional ICU type model
if SITE_CLASSIFICATION_FILE.is_file():
    classes = pd.read_csv(SITE_CLASSIFICATION_FILE, dtype=str)[["DSITEID", "HospitalClassification"]]
    typed = cohort.merge(classes, on="DSITEID", how="left", validate="many_to_one")
    if len(typed) != len(cohort):
        raise ValueError("the site classification merge changed the cohort size: check for duplicate DSITEID values")
    print("Cohort rows with no classification:", suppress(typed["HospitalClassification"].isna().sum()))
    typed = typed.dropna(subset=["HospitalClassification"])
    expo = pd.get_dummies(typed["ralos_band"].astype(str), prefix="ralos_band", prefix_sep="=", dtype=float).drop(columns=f"ralos_band={RALOS_REFERENCE}")
    X = sm.add_constant(pd.concat([expo, typed[["anzrod_logit"]],
                                   pd.get_dummies(typed["HospitalClassification"], prefix="type", drop_first=True, dtype=float),
                                   pd.get_dummies(typed["caretype"], prefix="caretype", drop_first=True, dtype=float),
                                   pd.get_dummies(typed["IcuAdmitYYYY"].astype(int), prefix="year", drop_first=True, dtype=float)], axis=1))
    for outcome in ["post_icu_death", "icu_readmission"]:
        gee = sm.GEE(typed[outcome].astype(float), X, groups=typed["site_code"], family=sm.families.Binomial(),
                     cov_struct=sm.cov_struct.Exchangeable()).fit()
        terms = [c for c in X.columns if c.startswith(("ralos_band", "type_"))] + ["anzrod_logit"]
        ci = gee.conf_int().loc[terms]
        results.append(pd.DataFrame({"term": terms, "odds_ratio": np.exp(gee.params[terms]).round(3),
                                     "ci_low": np.exp(ci[0]).round(3), "ci_high": np.exp(ci[1]).round(3),
                                     "p_value": gee.pvalues[terms].round(4)}).assign(outcome=outcome, exposure="ralos_band", group="all, ICU type GEE"))
        info.append({"outcome": outcome, "exposure": "ralos_band", "group": "all, ICU type GEE", "n": suppress(len(typed)),
                     "events": suppress(typed[outcome].sum()), "sites": typed["site_code"].nunique()})
else:
    print("No site classification file at", SITE_CLASSIFICATION_FILE.name, "| ICU type is absorbed by the unit fixed effect")
''')

md(r'''
## 7. Figure

Adjusted odds ratios (95% CI) for each RALOS band against stays within 25% of predicted, by outcome and group. A log scale makes ratios above and below 1 look equally far.
''')

code(r'''
# forest plot of the primary exposure
odds_ratios = pd.concat(results, ignore_index=True)
plot_rows = odds_ratios[odds_ratios["term"].str.startswith("ralos_band=") & ~odds_ratios["group"].str.contains("GEE")]
groups = ["all", f"elective {SUBGROUP_FROM_YEAR}+", f"emergency {SUBGROUP_FROM_YEAR}+"]
colours = {"all": "#222222", f"elective {SUBGROUP_FROM_YEAR}+": "#4C72B0", f"emergency {SUBGROUP_FROM_YEAR}+": "#C44E52"}
bands = [b for b in RALOS_LABELS if b != RALOS_REFERENCE]
fig, axes = plt.subplots(1, 2, figsize=(10, 4), facecolor="white", sharey=True)
for ax, outcome, title in zip(axes, ["post_icu_death", "icu_readmission"], ["Death in hospital after ICU", "ICU readmission"]):
    for k, group in enumerate(groups):
        r = plot_rows[(plot_rows["outcome"] == outcome) & (plot_rows["group"] == group)].set_index("term")
        y = np.arange(len(bands)) + (k - 1) * 0.22
        orr = r.loc[[f"ralos_band={b}" for b in bands]]
        ax.errorbar(orr["odds_ratio"], y, xerr=[orr["odds_ratio"] - orr["ci_low"], orr["ci_high"] - orr["odds_ratio"]],
                    fmt="o", color=colours[group], label=group, capsize=2, markersize=4)
    ax.axvline(1, color="#999999", linewidth=0.8)
    ax.set_xscale("log")
    ax.set_title(title)
    ax.set_xlabel(f"Adjusted odds ratio (ref: RALOS {RALOS_REFERENCE})")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
axes[0].set_yticks(np.arange(len(bands)), [f"RALOS {b}" for b in bands])
axes[0].legend(frameon=False, fontsize=8)
fig.savefig(OUT / "odds_ratios.png", dpi=150, bbox_inches="tight")
plt.close(fig)
''')

md(r'''
## Save
''')

code(r'''
# odds ratios and model facts
odds_ratios.to_csv(OUT / "odds_ratios.csv", index=False)
pd.DataFrame(info).to_csv(OUT / "model_info.csv", index=False)
print("Output:", ", ".join(p.name for p in sorted(OUT.iterdir())))
''')

if __name__ == "__main__":
    print(write_notebook("4 Efficiency and outcome", cells))
