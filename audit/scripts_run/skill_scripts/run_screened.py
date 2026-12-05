"""Run a notebook (.ipynb) or script (.py) headless and report only whether it worked.

Nothing the code prints is shown. Error messages are shown only when they cannot be quoting
data values: parse and conversion errors often quote a cell, so their messages are withheld.
Notebook outputs are saved into the notebook for the user; do not read that notebook afterwards.

Usage: python run_screened.py "<file>" [--cwd <project folder>] [--timeout <seconds>]
"""
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

# exception types whose messages are usually about code, not data
SAFE_TYPES = {"ValueError", "KeyError", "NameError", "ModuleNotFoundError", "ImportError", "AttributeError",
              "TypeError", "FileNotFoundError", "SyntaxError", "IndentationError", "ZeroDivisionError",
              "AssertionError", "IndexError", "MemoryError", "RuntimeError"}
# words that suggest a message quotes a data value
RISKY = re.compile(r"csv|parse|conver|invalid value|invalid literal|row|could not|unable to|cannot cast|"
                   r"string to|unconverted|does not match format|time data|out of bounds|'.{20,}'", re.I)


def screen(ename: str, evalue: str) -> str:
    """Message as shown: withheld unless the type is safe and nothing in it looks like data."""
    if ename in SAFE_TYPES and not RISKY.search(evalue):
        return evalue[:400]
    return "[message withheld: it may quote data values]"


def code_lines(traceback_text: str) -> list[str]:
    """Only the lines of a traceback that show code locations."""
    clean = re.sub(r"\x1b\[[0-9;]*m", "", traceback_text)
    keep = []
    for line in clean.splitlines():
        s = line.strip()
        if s.startswith("--->") or re.match(r'^File ".*", line \d+', s) or re.match(r"^Cell In\[\d+\], line \d+", s):
            keep.append(s[:160])
    return keep[-6:]


def run_notebook(path: Path, cwd: Path, timeout) -> int:
    import nbformat
    from nbclient import NotebookClient
    from nbclient.exceptions import CellExecutionError

    nb = nbformat.read(path, as_version=4)
    client = NotebookClient(nb, timeout=timeout, kernel_name=nb.metadata.get("kernelspec", {}).get("name", "python3"),
                            resources={"metadata": {"path": str(cwd)}})
    t0 = time.time()
    status = 0
    try:
        client.execute()
        print(f"OK: {path.name} ran in {time.time() - t0:.0f}s")
    except CellExecutionError:
        status = 1
        for i, cell in enumerate(nb.cells):
            for out in cell.get("outputs", []):
                if out.get("output_type") == "error":
                    first = cell.source.splitlines()[0] if cell.source else ""
                    print(f"ERROR in cell {i} ({first[:90]})")
                    print(f"  {out.get('ename', '')}: {screen(out.get('ename', ''), out.get('evalue', ''))}")
                    for line in code_lines("\n".join(out.get("traceback", []))):
                        print("   ", line)
    finally:
        nbformat.write(nb, path)
    return status


def run_script(path: Path, cwd: Path, timeout) -> int:
    t0 = time.time()
    proc = subprocess.run([sys.executable, str(path)], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)
    # stdout is discarded: scripts write their results to the output folder, not the console
    if proc.returncode == 0:
        print(f"OK: {path.name} ran in {time.time() - t0:.0f}s")
        return 0
    print(f"ERROR: {path.name} exited with code {proc.returncode}")
    last = [l for l in proc.stderr.strip().splitlines() if l.strip()]
    final = last[-1] if last else ""
    m = re.match(r"^([A-Za-z_][\w.]*?)(?::\s(.*))?$", final)
    if m:
        ename = m.group(1).split(".")[-1]
        print(f"  {ename}: {screen(ename, m.group(2) or '')}")
    for line in code_lines(proc.stderr):
        print("   ", line)
    return proc.returncode


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--cwd", default=None)
    ap.add_argument("--timeout", type=int, default=None)
    a = ap.parse_args()
    f = Path(a.file).resolve()
    cwd = Path(a.cwd).resolve() if a.cwd else f.parent
    sys.exit(run_notebook(f, cwd, a.timeout) if f.suffix == ".ipynb" else run_script(f, cwd, a.timeout))
