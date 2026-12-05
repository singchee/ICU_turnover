from nbtools import write_notebook

cells = []
md = lambda s: cells.append(("md", s))
code = lambda s: cells.append(("code", s))

md(r'''
# 1 File structure check

Checks the structure and syntax of the ANZICS CORE Adult Patient Database (APD) extract before any analysis reads it: encoding, line endings, delimiter, header, malformed rows, and a type and missingness profile of every column. It streams the ~2 GB file and never holds it in memory. This is the first stage: later notebooks take their column names and types from this check.

- **Reads:** `2416_APD.csv` (data folder)
- **Writes:** `apd_column_profile.csv`, `apd_file_report.json` in the data folder (`ICU_turnover derived`), because they hold value ranges from the data; `file_summary.csv`, `column_summary.csv`, `issues.txt` in `Output/File_Structure`, which hold only types, counts and missingness

Hospital, site and patient values are never printed or drawn. No raw rows are printed or saved.
''')

code(r'''
# Libraries and the shared paths and study-design numbers (settings.py); versions printed so a rerun can be matched
%load_ext autotime
import codecs
import csv
import io
import json
import re
import time
from collections import Counter
from datetime import datetime

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
from IPython.display import display

from settings import *

print("pandas", pd.__version__, "| pyarrow", pa.__version__)

# stop now, not halfway through, if the extract is not where settings.py says
if not APD_FILE.is_file():
    raise ValueError(f"APD extract not found at {APD_FILE}: check DATA_DIR and APD_FILE in settings.py, then restart the kernel")

OUT = OUTPUT_DIR / "File_Structure"
OUT.mkdir(parents=True, exist_ok=True)
DERIVED_DIR.mkdir(parents=True, exist_ok=True)
t_start = time.time()
''')

md(r'''
## 1. File metadata and encoding

The encoding is settled first because every later read depends on it. A byte-order mark decides it outright; otherwise a 4 MB sample is tried as UTF-8, and only if that fails is the encoding guessed with `charset-normalizer`.
''')

code(r'''
# file size and dates, then the encoding from the byte-order mark or a 4 MB sample
BOMS = [  # UTF-32 LE is tested before UTF-16 LE because they share a prefix
    (codecs.BOM_UTF32_LE, "utf-32-le", "UTF-32 LE"),
    (codecs.BOM_UTF32_BE, "utf-32-be", "UTF-32 BE"),
    (codecs.BOM_UTF8, "utf-8-sig", "UTF-8"),
    (codecs.BOM_UTF16_LE, "utf-16-le", "UTF-16 LE"),
    (codecs.BOM_UTF16_BE, "utf-16-be", "UTF-16 BE"),
]


def human_bytes(n: float) -> str:
    """File size as text, e.g. 1.92 GB."""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.2f} {unit}"
        n /= 1024
    return str(n)


def detect_encoding(path, sample_size: int = 4 << 20) -> dict:
    """Codec, byte-order mark and how the codec was decided."""
    with open(path, "rb") as f:
        head = f.read(sample_size)
    for bom, codec, label in BOMS:
        if head.startswith(bom):
            return {"codec": codec, "bom": label, "method": "byte-order mark"}
    try:
        head.decode("utf-8")
        return {"codec": "utf-8", "bom": None, "method": "sample decodes as UTF-8"}
    except UnicodeDecodeError as e:
        # a multibyte character cut off at the end of the sample is not a real error
        if e.start >= len(head) - 3:
            return {"codec": "utf-8", "bom": None, "method": "sample decodes as UTF-8"}
    from charset_normalizer import from_bytes
    best = from_bytes(head).best()
    return {"codec": best.encoding if best else "latin-1", "bom": None, "method": "charset-normalizer guess"}


st = APD_FILE.stat()
report = {
    "generated": datetime.now().isoformat(timespec="seconds"),
    "file": {
        "name": APD_FILE.name,
        "size_bytes": st.st_size,
        "size": human_bytes(st.st_size),
        "modified": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
    },
}
report["encoding"] = enc = detect_encoding(APD_FILE)
print("File:", report["file"]["size"], "| modified", report["file"]["modified"])
print("Encoding:", enc["codec"], "| byte-order mark:", enc["bom"], "| decided by:", enc["method"])
''')

md(r'''
## 2. Raw byte scan

One pass over the raw bytes counts line endings, NUL bytes, non-ASCII bytes, quote characters and bytes that do not decode. Comparing physical lines with parsed records (section 4) shows whether line breaks sit inside quoted fields. `RUN_RAW_SCAN = False` in settings.py skips this pass for a quick trial.
''')

code(r'''
# byte-level pass: line endings, NULs, non-ASCII bytes, quotes and decode errors (no text is kept)
def progress(msg: str) -> None:
    """Overwrite one progress line."""
    print(f"\r  {msg:<70}", end="", flush=True)


def raw_scan(path, codec: str, chunk_size: int) -> dict:
    """Byte counts for the whole file."""
    size = path.stat().st_size
    errors = {"count": 0, "first_offset": None}
    state = {"offset": 0}

    def on_decode_error(exc: UnicodeDecodeError):
        errors["count"] += 1
        if errors["first_offset"] is None:
            errors["first_offset"] = state["offset"] + exc.start
        return ("�", exc.end)

    codecs.register_error("apd_count", on_decode_error)
    decoder = codecs.getincrementaldecoder(codec)(errors="apd_count")
    non_ascii = bytes(range(128, 256))

    crlf = lf = cr = nul = n_non_ascii = dquote = squote = 0
    prev_ended_cr = False
    last_byte = b""
    t0 = time.time()
    with open(path, "rb") as f:
        while chunk := f.read(chunk_size):
            # a CRLF split across two chunks is counted once here
            if prev_ended_cr and chunk[:1] == b"\n":
                crlf += 1
            crlf += chunk.count(b"\r\n")
            lf += chunk.count(b"\n")
            cr += chunk.count(b"\r")
            nul += chunk.count(b"\x00")
            dquote += chunk.count(b'"')
            squote += chunk.count(b"'")
            n_non_ascii += len(chunk) - len(chunk.translate(None, non_ascii))
            decoder.decode(chunk)
            prev_ended_cr = chunk.endswith(b"\r")
            last_byte = chunk[-1:]
            state["offset"] += len(chunk)
            progress(f"raw scan {100 * state['offset'] / size:5.1f}%  ({human_bytes(state['offset'])})")
    decoder.decode(b"", final=True)
    print()

    lone_lf, lone_cr = lf - crlf, cr - crlf
    kinds = {k: v for k, v in {"CRLF": crlf, "LF": lone_lf, "CR": lone_cr}.items() if v}
    if not kinds:
        style = "none (single line)"
    elif len(kinds) == 1:
        style = next(iter(kinds))
    else:
        style = "MIXED: " + ", ".join(f"{k}={v:,}" for k, v in kinds.items())
    ends_with_newline = last_byte in (b"\n", b"\r")
    return {
        "line_ending_style": style,
        "crlf_count": crlf,
        "lone_lf_count": lone_lf,
        "lone_cr_count": lone_cr,
        "physical_lines": crlf + lone_lf + lone_cr + (0 if ends_with_newline or size == 0 else 1),
        "ends_with_newline": ends_with_newline,
        "nul_bytes": nul,
        "non_ascii_bytes": n_non_ascii,
        "double_quote_chars": dquote,
        "single_quote_chars": squote,
        "decode_errors": errors["count"],
        "first_decode_error_byte_offset": errors["first_offset"],
        "seconds": round(time.time() - t0, 1),
    }


if RUN_RAW_SCAN:
    report["raw_scan"] = raw = raw_scan(APD_FILE, enc["codec"], CHUNK_MB << 20)
    print("Line endings:", raw["line_ending_style"], "| physical lines:", f"{raw['physical_lines']:,}",
          "| ends with newline:", raw["ends_with_newline"])
    print("NUL bytes (should be 0):", raw["nul_bytes"], "| decode errors (should be 0):", raw["decode_errors"],
          "| non-ASCII bytes:", f"{raw['non_ascii_bytes']:,}")
else:
    print("Raw scan skipped (RUN_RAW_SCAN = False in settings.py)")
''')

md(r'''
## 3. Dialect and header

The delimiter and quoting are sniffed from the first 1 MB; if the sniffer fails, a plain comma-separated file is assumed. Column names are checked for duplicates (exact and ignoring case), padding and characters that would need quoting in code. Duplicate names get a `__dup2` suffix so every column can be profiled.
''')

code(r'''
# delimiter, quoting and the header row; checks on the column names
def sniff_dialect_and_header(path, codec: str, sample_size: int = 1 << 20) -> tuple[dict, list[str]]:
    """Dialect settings and the header names."""
    with open(path, "rb") as f:
        raw_bytes = f.read(sample_size)
    text = raw_bytes.decode(codec, errors="replace")
    # the sample usually ends mid-record, so it is cut back to the last line break
    cut = max(text.rfind("\n"), text.rfind("\r"))
    if cut > 0:
        text = text[:cut]
    try:
        d = csv.Sniffer().sniff(text, delimiters=",\t;|")
        dialect = {"delimiter": d.delimiter, "quotechar": d.quotechar or '"', "doublequote": d.doublequote,
                   "skipinitialspace": d.skipinitialspace, "method": "csv.Sniffer"}
    except csv.Error:
        dialect = {"delimiter": ",", "quotechar": '"', "doublequote": True, "skipinitialspace": False,
                   "method": "fallback (sniffer failed)"}
    reader = csv.reader(io.StringIO(text), delimiter=dialect["delimiter"], quotechar=dialect["quotechar"],
                        doublequote=dialect["doublequote"])
    return dialect, next(reader)


def check_header(header: list[str]) -> dict:
    """Problems with the column names."""
    exact = Counter(header)
    folded = Counter(h.strip().lower() for h in header)
    ident = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

    def case_style(h: str) -> str:
        letters = [c for c in h if c.isalpha()]
        if not letters:
            return "no letters"
        if all(c.isupper() for c in letters):
            return "UPPER"
        if all(c.islower() for c in letters):
            return "lower"
        return "Mixed"

    return {
        "n_columns": len(header),
        "empty_names": [i for i, h in enumerate(header) if not h.strip()],
        "duplicate_names": sorted(h for h, c in exact.items() if c > 1),
        "duplicates_ignoring_case": sorted(h for h, c in folded.items() if c > 1),
        "names_with_padding": [h for h in header if h != h.strip()],
        "names_not_identifier_safe": [h for h in header if not ident.match(h.strip())],
        "names_with_bom_char": [h for h in header if "﻿" in h],
        "case_styles": dict(Counter(case_style(h) for h in header)),
    }


def unique_names(header: list[str]) -> list[str]:
    """Header names made unique and non-empty."""
    seen = Counter()
    out = []
    for i, h in enumerate(header):
        name = h.strip().lstrip("﻿") or f"_unnamed_{i}"
        seen[name] += 1
        out.append(name if seen[name] == 1 else f"{name}__dup{seen[name]}")
    return out


dialect, header = sniff_dialect_and_header(APD_FILE, enc["codec"])
report["dialect"] = dialect
report["header"] = check_header(header)
report["header"]["names"] = header
names = unique_names(header)

print("Delimiter:", repr(dialect["delimiter"]), "| quote:", repr(dialect["quotechar"]), "| decided by:", dialect["method"])
print("Columns:", len(header), "| duplicate names (should be 0):", len(report["header"]["duplicate_names"]),
      "| empty names (should be 0):", len(report["header"]["empty_names"]),
      "| name case styles:", report["header"]["case_styles"])
''')

md(r'''
## 4. Parse and profile every column

Every field is read as text, so nothing is converted silently. Each value is trimmed and given the first syntax class it matches (integer, decimal, date, ...). Rows with the wrong number of fields are counted and skipped; their text is never recorded. Distinct values are counted only up to `DISTINCT_CAP`, so identifier columns do not fill memory.

Ranges (minimum and maximum) are kept only for numeric and date classes, never for free text, so no name can appear in them. They stay in the data folder.
''')

code(r'''
# the column profiler: value classes, emptiness, padding, null-like tokens, lengths, shapes and distinct counts
# syntax classes, tested in order on the trimmed value; the first match wins
VALUE_CLASSES = [
    ("integer", r"^[+-]?\d+$"),
    ("decimal", r"^[+-]?(\d+\.\d*|\.\d+)$"),
    ("scientific", r"^[+-]?(\d+\.?\d*|\.\d+)[eE][+-]?\d+$"),
    ("datetime", r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$"),
    ("date", r"^\d{4}-\d{2}-\d{2}$"),
    ("date_dmy", r"^\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}$"),
    ("time", r"^\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?$"),
    ("year_span", r"^\d{4}[-/]\d{2,4}$"),
    ("alpha", r"^[A-Za-z]+$"),
    ("alnum", r"^[A-Za-z0-9]+$"),
]
NUMERIC_CLASSES = {"integer", "decimal", "scientific"}
SORTABLE_TEXT_CLASSES = {"datetime", "date", "time", "year_span"}  # for these, text order is time order

NULL_TOKENS = ["NULL", "NA", "N/A", "NAN", "NONE", "NIL", "MISSING", ".", "-", "?", "#N/A", "UNKNOWN"]
NULL_TOKEN_SET = pa.array(NULL_TOKENS, pa.string())

SHAPE_MAX_LEN = 40  # shapes longer than this are cut, as long text is free text anyway
SHAPE_COUNTER_LIMIT = 10_000  # above this many shapes, only the commonest are kept


def value_counts(arr: pa.Array) -> list[tuple]:
    """(value, count) pairs."""
    vc = pc.value_counts(arr)
    return list(zip(vc.field("values").to_pylist(), vc.field("counts").to_pylist()))


def count_true(mask) -> int:
    """Number of True values in a boolean array."""
    return pc.sum(mask).as_py() or 0


class ColumnProfile:
    """Running profile of one column, updated one parser block at a time."""

    def __init__(self, name: str, position: int, distinct_cap: int):
        self.name, self.position, self.cap = name, position, distinct_cap
        self.n = self.empty = self.padded = self.leading_zero = self.max_decimals = 0
        self.min_len = self.max_len = None
        self.null_tokens = Counter()
        self.classes = Counter()
        self.shapes = Counter()
        self.shapes_truncated = False
        self.ranges = {}
        self.distinct = set()

    def _range(self, cls: str, lo, hi) -> None:
        if cls in self.ranges:
            r = self.ranges[cls]
            r[0], r[1] = min(r[0], lo), max(r[1], hi)
        else:
            self.ranges[cls] = [lo, hi]

    def update(self, arr: pa.Array) -> None:
        self.n += len(arr)
        nonempty = arr.filter(pc.not_equal(arr, ""))
        self.empty += len(arr) - len(nonempty)
        if len(nonempty) == 0:
            return

        lens = pc.min_max(pc.utf8_length(nonempty))
        lo, hi = lens["min"].as_py(), lens["max"].as_py()
        self.min_len = lo if self.min_len is None else min(self.min_len, lo)
        self.max_len = hi if self.max_len is None else max(self.max_len, hi)

        val = pc.utf8_trim_whitespace(nonempty)
        self.padded += len(nonempty) - count_true(pc.equal(val, nonempty))

        upper = pc.utf8_upper(val)
        is_token = pc.is_in(upper, value_set=NULL_TOKEN_SET)
        if count_true(is_token):
            self.null_tokens.update(dict(value_counts(upper.filter(is_token))))

        # value classes, peeling matched values off so each value is counted once
        remaining = val
        for cls, pattern in VALUE_CLASSES:
            if len(remaining) == 0:
                break
            m = pc.match_substring_regex(remaining, pattern=pattern)
            k = count_true(m)
            if not k:
                continue
            self.classes[cls] += k
            subset = remaining.filter(m)
            if cls in NUMERIC_CLASSES:
                try:
                    mm = pc.min_max(pc.cast(subset, pa.float64()))
                    self._range("numeric", mm["min"].as_py(), mm["max"].as_py())
                except pa.ArrowInvalid:
                    vals = [float(x) for x in subset.to_pylist()]
                    self._range("numeric", min(vals), max(vals))
                if cls == "integer":
                    self.leading_zero += count_true(pc.match_substring_regex(subset, pattern=r"^[+-]?0\d"))
                elif cls == "decimal":
                    frac = pc.replace_substring_regex(subset, pattern=r"^[^.]*\.", replacement="")
                    self.max_decimals = max(self.max_decimals, pc.max(pc.utf8_length(frac)).as_py() or 0)
            elif cls in SORTABLE_TEXT_CLASSES:
                mm = pc.min_max(subset)
                self._range(cls, mm["min"].as_py(), mm["max"].as_py())
            remaining = remaining.filter(pc.invert(m))
        if len(remaining):
            self.classes["other"] += len(remaining)

        # shapes: digits become 9, letters A, line breaks ¶, tabs →; cut at SHAPE_MAX_LEN
        shp = pc.replace_substring_regex(val, pattern=r"[0-9]", replacement="9")
        shp = pc.replace_substring_regex(shp, pattern=r"[A-Za-z]", replacement="A")
        shp = pc.replace_substring_regex(shp, pattern=r"\r\n|\n|\r", replacement="¶")
        shp = pc.replace_substring_regex(shp, pattern=r"\t", replacement="→")
        shp = pc.utf8_slice_codeunits(shp, start=0, stop=SHAPE_MAX_LEN)
        self.shapes.update(dict(value_counts(shp)))
        if len(self.shapes) > SHAPE_COUNTER_LIMIT:
            self.shapes = Counter(dict(self.shapes.most_common(SHAPE_COUNTER_LIMIT // 5)))
            self.shapes_truncated = True

        if self.distinct is not None:
            u = pc.unique(val)
            if len(u) + len(self.distinct) > self.cap:
                self.distinct = None  # over the cap: stop tracking
            else:
                self.distinct.update(u.to_pylist())

    def dominant(self) -> tuple[str, float]:
        """Commonest value class and the share of non-empty values in it."""
        nonempty = self.n - self.empty
        if not nonempty:
            return "empty", 1.0
        merged = Counter()
        for cls, c in self.classes.items():
            merged["numeric" if cls in NUMERIC_CLASSES else cls] += c
        cls, c = merged.most_common(1)[0]
        if cls == "numeric":
            cls = "integer" if {k for k in self.classes if k in NUMERIC_CLASSES} == {"integer"} else "decimal"
        return cls, c / nonempty

    def summary(self, show_levels: int) -> dict:
        dom, purity = self.dominant()
        nonempty = self.n - self.empty
        lo = hi = None
        if dom in ("integer", "decimal") and "numeric" in self.ranges:
            lo, hi = (int(x) if float(x).is_integer() else x for x in self.ranges["numeric"])
        elif dom in self.ranges:
            lo, hi = self.ranges[dom]
        row = {
            "position": self.position,
            "column": self.name,
            "inferred_type": dom,
            "type_purity": round(purity, 4),
            "value_classes": "; ".join(f"{k}:{v}" for k, v in self.classes.most_common()),
            "n_rows": self.n,
            "n_empty": self.empty,
            "pct_empty": round(100 * self.empty / self.n, 2) if self.n else None,
            "n_padded": self.padded,
            "null_like_tokens": "; ".join(f"{k}:{v}" for k, v in self.null_tokens.most_common()),
            "min_len": self.min_len,
            "max_len": self.max_len,
            "n_distinct": len(self.distinct) if self.distinct is not None else f">{self.cap}",
            "leading_zero_ints": self.leading_zero,
            "max_decimal_places": self.max_decimals or None,
            "min": lo,
            "max": hi,
            "n_shapes": f"{len(self.shapes)}+" if self.shapes_truncated else len(self.shapes),
            "top_shapes": " | ".join(f"{s} ({100 * c / nonempty:.1f}%)" for s, c in self.shapes.most_common(5))
            if nonempty else "",
        }
        if show_levels and self.distinct is not None and 0 < len(self.distinct) <= show_levels:
            row["levels"] = sorted(self.distinct, key=str)
        return row
''')

code(r'''
# stream the file through the profiler; rows with the wrong number of fields are counted and skipped
invalid = {"count": 0, "by_field_count": Counter()}


def on_invalid(row) -> str:
    # the row text is deliberately not recorded
    invalid["count"] += 1
    invalid["by_field_count"][row.actual_columns] += 1
    return "skip"


arrow_codec = "utf8" if enc["codec"] in ("utf-8", "utf-8-sig") else enc["codec"]
reader = pacsv.open_csv(
    APD_FILE,
    read_options=pacsv.ReadOptions(column_names=names, skip_rows=1, encoding=arrow_codec, block_size=BLOCK_MB << 20),
    parse_options=pacsv.ParseOptions(delimiter=dialect["delimiter"], quote_char=dialect["quotechar"],
                                     double_quote=dialect["doublequote"], newlines_in_values=True,
                                     invalid_row_handler=on_invalid),
    convert_options=pacsv.ConvertOptions(column_types={n: pa.string() for n in names}, strings_can_be_null=False,
                                         quoted_strings_can_be_null=False, null_values=[]),
)
profiles = [ColumnProfile(n, i, DISTINCT_CAP) for i, n in enumerate(names)]
records = 0
t0 = time.time()
for batch in reader:
    for i, prof in enumerate(profiles):
        prof.update(batch.column(i))
    records += batch.num_rows
    progress(f"parsed {records:,} records  ({records / max(time.time() - t0, 1e-6):,.0f} per s)")
    if MAX_ROWS and records >= MAX_ROWS:
        break
print()

report["parse"] = parse = {
    "records_parsed": records,
    "stopped_early_at_max_rows": bool(MAX_ROWS and records >= MAX_ROWS),
    "invalid_rows": {"count": invalid["count"], "by_actual_field_count": dict(invalid["by_field_count"]),
                     "expected_field_count": len(names)},
    "seconds": round(time.time() - t0, 1),
}
summaries = [p.summary(SHOW_LEVELS) for p in profiles]
levels = {s["column"]: s.pop("levels") for s in summaries if "levels" in s}
column_profile = pd.DataFrame(summaries)
for c in ("min_len", "max_len", "max_decimal_places"):
    column_profile[c] = column_profile[c].astype("Int64")
report["type_summary"] = column_profile["inferred_type"].value_counts().to_dict()
del reader, profiles

print("Records:", f"{records:,}", "| malformed rows skipped (should be 0):", invalid["count"],
      "| seconds:", parse["seconds"])
print("Columns profiled:", len(column_profile), f"(should be {len(header)})")
print("Columns by inferred type:", report["type_summary"])
''')

code(r'''
# the profile on screen: ranges shown for numeric and date columns only (free text has none)
with pd.option_context("display.max_rows", None, "display.max_colwidth", 80):
    display(column_profile[["position", "column", "inferred_type", "type_purity", "pct_empty", "min_len", "max_len",
                            "n_distinct", "max_decimal_places", "min", "max", "top_shapes"]])
''')

md(r'''
## 5. Issues to note

Each check below names columns only, never values. Records fewer than physical lines (after the header and any skipped rows) means some quoted fields hold line breaks.
''')

code(r'''
# plain-language list of anything that a later notebook must handle
def column_list(mask) -> str:
    """Column names for a mask, cut at 15."""
    sel = column_profile.loc[mask, "column"].tolist()
    return ", ".join(sel[:15]) + (f" ... (+{len(sel) - 15})" if len(sel) > 15 else "")


issues = []
if enc["bom"]:
    issues.append(f"File starts with a {enc['bom']} byte-order mark (read with encoding='{enc['codec']}').")
if RUN_RAW_SCAN:
    if raw["decode_errors"]:
        issues.append(f"{raw['decode_errors']:,} bytes do not decode as {enc['codec']}.")
    if raw["line_ending_style"].startswith("MIXED"):
        issues.append(f"Mixed line endings: {raw['line_ending_style']}.")
    if raw["nul_bytes"]:
        issues.append(f"{raw['nul_bytes']:,} NUL bytes in the file.")
    if not raw["ends_with_newline"]:
        issues.append("File does not end with a newline (the last record may be cut off).")
    if not parse["stopped_early_at_max_rows"]:
        embedded = raw["physical_lines"] - 1 - records - invalid["count"]
        report["embedded_newlines_estimate"] = embedded
        if embedded:
            issues.append(f"About {embedded:,} line breaks sit inside quoted fields (records differ from physical lines).")
for key, label in [("duplicate_names", "Duplicate column names"),
                   ("duplicates_ignoring_case", "Column names equal ignoring case"),
                   ("names_with_padding", "Column names with leading or trailing spaces"),
                   ("empty_names", "Empty column names at positions")]:
    if report["header"][key]:
        issues.append(f"{label}: {report['header'][key]}")
if len(report["header"]["case_styles"]) > 1:
    issues.append(f"Column names mix letter case: {report['header']['case_styles']}")
if invalid["count"]:
    issues.append(f"{invalid['count']:,} rows have the wrong number of fields and were skipped "
                  f"(counts by number of fields: {dict(invalid['by_field_count'])}).")

checks = [
    (column_profile["inferred_type"] == "empty", "Columns that are entirely empty"),
    ((column_profile["type_purity"] < 1) & (column_profile["inferred_type"] != "empty"), "Columns with mixed value classes"),
    (column_profile["n_padded"] > 0, "Columns with whitespace-padded values"),
    (column_profile["null_like_tokens"] != "", "Columns holding null-like tokens (NULL, NA, ., -)"),
    (column_profile["leading_zero_ints"] > 0, "Integer columns with leading zeros (codes: keep as text)"),
    (column_profile["pct_empty"] >= 50, "Columns at least 50% empty"),
]
for mask, label in checks:
    if mask.any():
        issues.append(f"{label} [{int(mask.sum())}]: {column_list(mask)}")
report["issues"] = issues
for item in issues or ["none found"]:
    print("-", item)
''')

md(r'''
## Save

Files that hold value ranges (and, if `SHOW_LEVELS` is on, column levels) go to the data folder. The files in `Output/File_Structure` hold column names, types, counts and missingness only, so they are safe to commit.
''')

code(r'''
# full profile and report to the data folder; names, types and counts only to Output/
report["elapsed_seconds"] = round(time.time() - t_start, 1)
if levels:
    report["levels"] = levels
column_profile.to_csv(DERIVED_DIR / "apd_column_profile.csv", index=False)
(DERIVED_DIR / "apd_file_report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

safe_columns = ["position", "column", "inferred_type", "type_purity", "value_classes", "n_rows", "n_empty", "pct_empty",
                "n_padded", "null_like_tokens", "min_len", "max_len", "n_distinct", "leading_zero_ints",
                "max_decimal_places"]
column_profile[safe_columns].to_csv(OUT / "column_summary.csv", index=False)

file_summary = {
    "size": report["file"]["size"],
    "encoding": enc["codec"],
    "byte_order_mark": enc["bom"],
    "delimiter": repr(dialect["delimiter"]),
    "n_columns": len(header),
    "records_parsed": records,
    "malformed_rows_skipped": invalid["count"],
    "stopped_early_at_max_rows": parse["stopped_early_at_max_rows"],
}
if RUN_RAW_SCAN:
    file_summary.update({k: raw[k] for k in ("line_ending_style", "physical_lines", "nul_bytes", "decode_errors")})
    file_summary["embedded_newlines_estimate"] = report.get("embedded_newlines_estimate")
pd.Series(file_summary, name="value").rename_axis("item").to_csv(OUT / "file_summary.csv")
(OUT / "issues.txt").write_text("\n".join(issues) or "none found", encoding="utf-8")

print("Data folder:", DERIVED_DIR)
print("Output:", OUT, "|", ", ".join(p.name for p in sorted(OUT.iterdir())))
''')

if __name__ == "__main__":
    print(write_notebook("1 File structure check", cells))
