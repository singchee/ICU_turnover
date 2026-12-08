# Fixed-effects logistic regression with site-clustered errors, shared by notebooks 4 and 5.
# Written out by hand because the statsmodels GLM solver ran out of memory on 2.2 million rows x about 237 columns (5 Dec 2026).
# Validated against statsmodels GLM with cluster-robust errors on simulated data: odds ratios identical, SE within 1e-10 (5 Dec 2026).

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.stats import chi2, norm

from settings import SMALL_CELL, SUBGROUP_FROM_YEAR


def suppress(n):
    """Count as written to Output/: '<5' for 1 to SMALL_CELL - 1."""
    n = int(n)
    return f"<{SMALL_CELL}" if 0 < n < SMALL_CELL else n


def subgroups(cohort: pd.DataFrame) -> dict:
    # the subgroup comparisons shared by notebooks 4 and 5: {definition: {group label: row mask}}, two groups each,
    # the elective-surgery group first; rows that fit neither group are left out of that comparison
    surgery = cohort["elective_surgery"]
    recent = cohort["IcuAdmitYYYY"] >= SUBGROUP_FROM_YEAR
    plain = lambda mask: mask.fillna(False).astype(bool)  # the cohort columns are nullable: a blank is in neither group
    return {
        # ELECT_SURG alone, every year: needs no PLAN_ICU (added 9 Dec 2026 at the user's request)
        "elective surgery": {"elective surgery": plain(surgery == 1), "not elective surgery": plain(surgery == 0)},
        # planned ICU admission after elective surgery (ELECT_SURG 1 and PLAN_ICU 1) vs any other admission,
        # from 2017 because PLAN_ICU is recorded from 2016 (prespecified 5 Dec 2026)
        f"planned elective surgery {SUBGROUP_FROM_YEAR}+": {
            f"planned elective surgery {SUBGROUP_FROM_YEAR}+": plain(recent & (cohort["admission_group"] == "elective")),
            f"emergency {SUBGROUP_FROM_YEAR}+": plain(recent & (cohort["admission_group"] == "emergency"))},
    }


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


def fit_logit(d: pd.DataFrame, outcome: str, exposure, reference=None, interaction_with=None) -> tuple:
    # fixed-effects logistic model (exposure + anzrod_logit + year + unit); returns the odds ratio table,
    # model facts, the fit and the interaction column names. exposure is one column (banded if reference is given)
    # or a list of continuous columns, e.g. spline terms
    events = d.groupby("site_code")[outcome].agg(["sum", "size"])
    informative = events.index[(events["sum"] > 0) & (events["sum"] < events["size"])]
    d = d[d["site_code"].isin(informative)]
    if reference is None:
        expo = d[[exposure] if isinstance(exposure, str) else list(exposure)].astype(float)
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
    parts += [pd.get_dummies(d["IcuAdmitYYYY"].astype(int), prefix="year", drop_first=True, dtype=float),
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


def rcs_basis(x, knots) -> np.ndarray:
    # restricted cubic spline basis (Harrell): x itself plus len(knots) - 2 non-linear terms, linear beyond the outer knots;
    # scaled by (last knot - first knot)^2 so the terms are on the scale of x
    x = np.asarray(x, dtype=float)
    t = np.asarray(knots, dtype=float)
    k = len(t)
    cube = lambda u: np.clip(u, 0, None) ** 3
    columns = [x]
    for j in range(k - 2):
        columns.append((cube(x - t[j]) - cube(x - t[k - 2]) * (t[k - 1] - t[j]) / (t[k - 1] - t[k - 2])
                        + cube(x - t[k - 1]) * (t[k - 2] - t[j]) / (t[k - 1] - t[k - 2])) / (t[k - 1] - t[0]) ** 2)
    return np.column_stack(columns)
