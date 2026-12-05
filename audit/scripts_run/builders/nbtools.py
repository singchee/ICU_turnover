"""Write notebooks from cell lists, and run them headless with error messages screened so no data values reach the console."""
import re
import sys
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbclient.exceptions import CellExecutionError

REPO = Path(r"C:\PyProjects\ICU_turnover")


def write_notebook(name: str, cells: list[tuple[str, str]]) -> Path:
    nb = nbformat.v4.new_notebook()
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    nb.metadata["language_info"] = {"name": "python"}
    for kind, src in cells:
        src = src.strip("\n")
        nb.cells.append(nbformat.v4.new_markdown_cell(src) if kind == "md" else nbformat.v4.new_code_cell(src))
    path = REPO / f"{name}.ipynb"
    nbformat.write(nb, path)
    return path


# messages from these errors can quote a cell of the data, so they are never shown
RISKY = re.compile(r"csv|parse|conver|invalid value|row|could not|unable to|cannot cast|string to", re.I)


def run_notebook(name: str) -> int:
    path = REPO / f"{name}.ipynb"
    nb = nbformat.read(path, as_version=4)
    client = NotebookClient(nb, timeout=None, kernel_name="python3", resources={"metadata": {"path": str(REPO)}})
    t0 = time.time()
    status = 0
    try:
        client.execute()
        print(f"OK: {name} ran in {time.time() - t0:.0f}s")
    except CellExecutionError:
        status = 1
        for i, cell in enumerate(nb.cells):
            for out in cell.get("outputs", []):
                if out.get("output_type") == "error":
                    first_line = cell.source.splitlines()[0] if cell.source else ""
                    ename, evalue = out.get("ename", ""), out.get("evalue", "")
                    # my own ValueError messages are plain sentences written in the notebook; others are screened
                    safe = ename in ("ValueError", "KeyError", "NameError", "ModuleNotFoundError", "ImportError",
                                     "AttributeError", "TypeError", "FileNotFoundError", "SyntaxError",
                                     "IndentationError") and not RISKY.search(evalue)
                    print(f"ERROR in cell {i} ({first_line[:90]})")
                    print(f"  {ename}: {evalue[:400] if safe else '[message withheld: it may quote data values]'}")
                    # code frames only (lines starting with '--->' show the code line, not data)
                    for tb in out.get("traceback", []):
                        clean = re.sub(r"\x1b\[[0-9;]*m", "", tb)
                        for line in clean.splitlines():
                            if line.strip().startswith("--->") or re.match(r"^\s*File .*line \d+", line):
                                print("   ", line.strip()[:160])
    finally:
        nbformat.write(nb, path)
    return status


if __name__ == "__main__":
    sys.exit(run_notebook(sys.argv[1]))
