"""Profile a data file's structure without printing or saving any values from it.

Writes to <output folder>:
  file_summary.csv    file size, format, encoding, record and column counts
  column_summary.csv  per column: inferred type, type purity, % empty, distinct count (capped), max length

No values, ranges or levels are written, so both files are safe for Claude to read.

Usage: python profile_structure.py "<data file: .csv/.txt/.parquet/.xlsx>" "<output folder>" [--distinct-cap 5000]
"""
import argparse
import codecs
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc

# syntax classes, tested in order on the trimmed value; the first match wins
CLASSES = [
    ("integer", r"^[+-]?\d+$"),
    ("decimal", r"^[+-]?(\d+\.\d*|\.\d+)([eE][+-]?\d+)?$"),
    ("datetime", r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?"),
    ("date", r"^(\d{4}-\d{2}-\d{2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})$"),
    ("time", r"^\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?$"),
    ("code_text", r"^[A-Za-z0-9_-]{1,12}$"),
]
NULL_TOKENS = pa.array(["NULL", "NA", "N/A", "NAN", "NONE", ".", "-", "?", "#N/A", "MISSING"])


class Column:
    """Running counts for one column."""

    def __init__(self, name: str, cap: int):
        self.name, self.cap = name, cap
        self.n = self.empty = self.null_tokens = 0
        self.max_len = 0
        self.classes = Counter()
        self.distinct = set()

    def update(self, arr: pa.Array) -> None:
        arr = pc.fill_null(arr.cast(pa.string()), "")
        self.n += len(arr)
        val = pc.utf8_trim_whitespace(arr)
        nonempty = val.filter(pc.not_equal(val, ""))
        self.empty += len(arr) - len(nonempty)
        if not len(nonempty):
            return
        self.max_len = max(self.max_len, pc.max(pc.utf8_length(nonempty)).as_py() or 0)
        self.null_tokens += pc.sum(pc.is_in(pc.utf8_upper(nonempty), value_set=NULL_TOKENS)).as_py() or 0
        remaining = nonempty
        for cls, pattern in CLASSES:
            if not len(remaining):
                break
            m = pc.match_substring_regex(remaining, pattern=pattern)
            k = pc.sum(m).as_py() or 0
            if k:
                self.classes[cls] += k
                remaining = remaining.filter(pc.invert(m))
        if len(remaining):
            self.classes["free_text"] += len(remaining)
        if self.distinct is not None:
            u = pc.unique(nonempty)
            if len(u) + len(self.distinct) > self.cap:
                self.distinct = None
            else:
                self.distinct.update(u.to_pylist())

    def row(self, position: int) -> dict:
        nonempty = self.n - self.empty
        top, k = self.classes.most_common(1)[0] if self.classes else ("empty", 0)
        return {"position": position, "column": self.name, "inferred_type": top,
                "type_purity": round(k / nonempty, 4) if nonempty else None,
                "value_classes": "; ".join(f"{c}:{v}" for c, v in self.classes.most_common()),
                "n_rows": self.n, "pct_empty": round(100 * self.empty / self.n, 2) if self.n else None,
                "n_null_like_tokens": self.null_tokens, "max_len": self.max_len,
                "n_distinct": len(self.distinct) if self.distinct is not None else f">{self.cap}"}


def batches(path: Path, summary: dict):
    """Yield pyarrow record batches of strings, filling the file summary as it goes."""
    suffix = path.suffix.lower()
    if suffix in (".csv", ".txt", ".tsv"):
        import pyarrow.csv as pacsv
        head = path.open("rb").read(1 << 20)
        encoding = "utf8"
        if head.startswith(codecs.BOM_UTF8):
            summary["byte_order_mark"] = "UTF-8"
        else:
            try:
                head.decode("utf-8")
            except UnicodeDecodeError as e:
                if e.start < len(head) - 3:
                    encoding = "latin1"
        import csv
        import io
        text = head.decode("utf-8", errors="replace").lstrip("﻿")
        first_line = text.splitlines()[0]
        delimiter = max([",", "	", ";", "|"], key=first_line.count)
        header = next(csv.reader(io.StringIO(first_line), delimiter=delimiter))
        # names made unique, so every column can be profiled
        seen, names = Counter(), []
        for i, h in enumerate(header):
            name = h.strip() or f"_unnamed_{i}"
            seen[name] += 1
            names.append(name if seen[name] == 1 else f"{name}__dup{seen[name]}")
        summary["duplicate_column_names"] = len(header) - len(set(h.strip() for h in header))
        summary.update({"format": "delimited text", "encoding": encoding, "delimiter": repr(delimiter)})
        invalid = Counter()

        def on_invalid(row):
            invalid["rows"] += 1  # row text is deliberately not kept
            return "skip"

        # every column is read as text, so no value is converted and no conversion error can quote one
        reader = pacsv.open_csv(
            path,
            read_options=pacsv.ReadOptions(encoding=encoding, block_size=32 << 20, column_names=names, skip_rows=1),
            parse_options=pacsv.ParseOptions(delimiter=delimiter, newlines_in_values=True, invalid_row_handler=on_invalid),
            convert_options=pacsv.ConvertOptions(column_types={n: pa.string() for n in names}, strings_can_be_null=False,
                                                 quoted_strings_can_be_null=False, null_values=[]),
        )
        for batch in reader:
            yield batch
        summary["malformed_rows_skipped"] = invalid["rows"]
    elif suffix == ".parquet":
        import pyarrow.parquet as pq
        summary["format"] = "parquet"
        for batch in pq.ParquetFile(path).iter_batches(batch_size=200_000):
            yield batch
    elif suffix in (".xlsx", ".xls"):
        summary["format"] = "excel (first sheet)"
        df = pd.read_excel(path, dtype=str).fillna("")
        yield pa.RecordBatch.from_pandas(df, preserve_index=False)
    else:
        raise SystemExit(f"Unsupported file type: {suffix}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("data_file")
    ap.add_argument("output_folder")
    ap.add_argument("--distinct-cap", type=int, default=5000)
    a = ap.parse_args()
    path, out = Path(a.data_file), Path(a.output_folder)
    out.mkdir(parents=True, exist_ok=True)
    summary = {"file_name": path.name, "size_mb": round(path.stat().st_size / 2**20, 1)}
    columns, records = None, 0
    for batch in batches(path, summary):
        if columns is None:
            columns = [Column(n, a.distinct_cap) for n in batch.schema.names]
        for col, arr in zip(columns, batch.columns):
            col.update(arr)
        records += batch.num_rows
    summary.update({"records": records, "n_columns": len(columns or [])})
    names = [c.name for c in columns or []]
    pd.Series(summary, name="value").rename_axis("item").to_csv(out / "file_summary.csv")
    pd.DataFrame([c.row(i) for i, c in enumerate(columns or [])]).to_csv(out / "column_summary.csv", index=False)
    print(f"Profiled {records:,} records x {len(names)} columns -> {out}")
