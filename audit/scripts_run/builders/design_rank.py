# aggregate-only diagnostic: rank of the notebook 4 design matrix and which column groups are zero or dependent
import sys
sys.path.insert(0, r"C:\PyProjects\ICU_turnover")
import numpy as np, pandas as pd
from scipy.linalg import qr
from settings import *

out = OUTPUT_DIR / "_diagnostics"
out.mkdir(parents=True, exist_ok=True)
d = pd.read_parquet(DERIVED_DIR / "efficiency_cohort.parquet")
d["ralos_band"] = pd.cut(d["RALOS"], RALOS_BANDS, labels=RALOS_LABELS, right=False)
d["site_code"] = d["DSITEID"].astype("category").cat.codes
d["caretype"] = d["CARETYPE"].astype("Int64").astype("string").fillna("missing")
ev = d.groupby("site_code")["post_icu_death"].agg(["sum", "size"])
d = d[d["site_code"].isin(ev.index[(ev["sum"] > 0) & (ev["sum"] < ev["size"])])]
expo = pd.get_dummies(d["ralos_band"].astype(str), prefix="ralos_band", prefix_sep="=", dtype=float).drop(columns=f"ralos_band={RALOS_REFERENCE}")
X = pd.concat([pd.Series(1.0, index=d.index, name="const").to_frame(), expo, d[["anzrod_logit"]],
               pd.get_dummies(d["caretype"], prefix="caretype", drop_first=True, dtype=float),
               pd.get_dummies(d["IcuAdmitYYYY"].astype(int), prefix="year", drop_first=True, dtype=float),
               pd.get_dummies(d["site_code"], prefix="unit", drop_first=True, dtype=float)], axis=1)
names = np.array(X.columns)
A = X.to_numpy()
XtX = A.T @ A
group = lambda n: "unit" if n.startswith("unit_") else n
rows = []
rows.append({"item": "columns", "value": len(names)})
rows.append({"item": "rank of X'X", "value": int(np.linalg.matrix_rank(XtX))})
rows.append({"item": "anzrod_logit non-finite (should be 0)", "value": int((~np.isfinite(d["anzrod_logit"])).sum())})
zero = names[A.sum(axis=0) == 0]
rows.append({"item": "all-zero columns", "value": "; ".join(sorted({group(n) for n in zero})) + f" (n={len(zero)})"})
_, R, piv = qr(XtX, pivoting=True)
diag = np.abs(np.diag(R))
dependent = names[piv[diag < diag.max() * 1e-10]]
units_dep = sum(n.startswith("unit_") for n in dependent)
rows.append({"item": "dependent columns (non-unit names)", "value": "; ".join(n for n in dependent if not n.startswith("unit_")) or "none"})
rows.append({"item": "dependent unit columns (count)", "value": units_dep})
levels = d["caretype"].value_counts()
rows.append({"item": "caretype levels with fewer than 5 rows", "value": int((levels < 5).sum())})
pd.DataFrame(rows).to_csv(out / "design_rank.csv", index=False)
