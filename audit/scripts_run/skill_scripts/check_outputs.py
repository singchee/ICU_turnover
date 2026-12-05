"""Check an output folder before Claude reads it. Prints file names, row counts and flags only, never values.

Flags:
  ROWS        more rows than --max-rows (possibly a row dump)
  IDENTIFIER  a column name matching --identifiers or a common identifier pattern
  SMALL_CELL  a count column holding a number from 1 to small-cell - 1 (not suppressed)
  FILE_TYPE   a file type this guard cannot check (anything but csv, md, txt, json, png, svg)

Usage: python check_outputs.py "<output folder>" [--identifiers "PatientID,MRN"] [--small-cell 5] [--max-rows 500]
Exit code 1 if any file is flagged. Read only the files listed as OK.
"""
import argparse
import re
import sys
from pathlib import Path

import pandas as pd

ID_PATTERN = re.compile(r"(^|_)(patient_?id|mrn|urn|slk|dslk\d*|medicare|ihi|name|surname|given_?name|dob|"
                        r"date_?of_?birth|birth_?date|address|street|phone|email|postcode)($|_)", re.I)
NOT_COUNTS = re.compile(r"^n_(distinct|unique|columns|rows|shapes|levels|missing_columns)$", re.I)  # counts of values or columns, not of people
COUNT_PATTERN = re.compile(r"^(n|count|freq|frequency|admissions|patients|deaths|events|records)$|^n_|_n$|_count$|^count_", re.I)
TEXT_TYPES = {".csv", ".md", ".txt", ".json"}
IMAGE_TYPES = {".png", ".svg"}


def check_csv(path: Path, ids: set[str], small: int, max_rows: int) -> tuple[int, list[str]]:
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    flags = []
    if len(table) > max_rows:
        flags.append(f"ROWS ({len(table):,} > {max_rows})")
    for col in table.columns:
        if col.lower() in ids or ID_PATTERN.search(col):
            flags.append(f"IDENTIFIER (column '{col}')")
        if COUNT_PATTERN.search(col) and not NOT_COUNTS.search(col):
            nums = pd.to_numeric(table[col], errors="coerce")
            n_small = int(((nums >= 1) & (nums < small) & (nums == nums.round())).sum())
            if n_small:
                flags.append(f"SMALL_CELL (column '{col}': {n_small} cells)")
    return len(table), flags


def check_text(path: Path) -> tuple[int, list[str]]:
    # naming an identifier column in prose is not a leak; long text files may be row dumps
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.count("\n") + 1
    flags = ["ROWS (long text file)"] if lines > 2000 or len(text) > 200_000 else []
    return lines, flags


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--identifiers", default="")
    ap.add_argument("--small-cell", type=int, default=5)
    ap.add_argument("--max-rows", type=int, default=500)
    a = ap.parse_args()
    ids = {s.strip().lower() for s in a.identifiers.split(",") if s.strip()}
    any_flag = False
    for p in sorted(Path(a.folder).rglob("*")):
        if p.is_dir():
            continue
        rel = p.relative_to(a.folder)
        if p.suffix.lower() == ".csv":
            rows, flags = check_csv(p, ids, a.small_cell, a.max_rows)
        elif p.suffix.lower() in TEXT_TYPES:
            rows, flags = check_text(p)
        elif p.suffix.lower() in IMAGE_TYPES:
            rows, flags = 0, []
        else:
            rows, flags = 0, [f"FILE_TYPE ({p.suffix})"]
        any_flag |= bool(flags)
        print(f"{'FLAG' if flags else 'OK  '} | {rel} | rows {rows:,}" + (" | " + "; ".join(flags) if flags else ""))
    sys.exit(1 if any_flag else 0)
