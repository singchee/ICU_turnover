# ICU_turnover

Analysis of the ANZICS Adult Patient Database (APD) extract.

## Setup

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\nbstripout --install   # strips notebook outputs on git add
```

Create a `.env` file (git-ignored) with the path to the extract:

```
APD_CSV=C:\path\to\2416_APD.csv
```

Select the `.venv` interpreter as the notebook kernel in VS Code, which loads `.env` into the kernel.

## Notebooks

- `EDA.ipynb`: streams the APD CSV (~2 GB) named by `APD_CSV` and profiles its structure: encoding, line endings, dialect, header checks, malformed rows, and per-column syntax (value classes, emptiness, padding, null-like tokens, lengths, value shapes, cardinality, ranges). It writes reports to `reports/`.

## Data governance

No patient data is stored in this repository. `.gitignore` excludes data files and `reports/`, and nbstripout removes cell outputs before they are committed.
