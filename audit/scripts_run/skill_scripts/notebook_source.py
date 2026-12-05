"""Print a notebook's code and markdown cells without any outputs, so it can be edited without seeing data.

Usage: python notebook_source.py "<notebook.ipynb>"
"""
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")
nb = json.load(open(sys.argv[1], encoding="utf-8"))
for i, cell in enumerate(nb["cells"]):
    print(f"##### CELL {i} [{cell['cell_type']}]")
    print("".join(cell["source"]))
