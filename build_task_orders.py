"""Build task_orders.json from Measurement.xlsx.

Usage:  python build_task_orders.py path/to/Measurement.xlsx

Session 1 = physical single tasks (MVC order) first, then cognitive single tasks (n-back order).
Session 2 = the combined n-back x MVC order listed in the Session2_taskorder sheet.
"""
import json
import re
import sys
from pathlib import Path

import openpyxl


def ints(text):
    return [int(x) for x in re.findall(r"\d+", str(text or ""))]


def main(xlsx_path):
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    orders = {}

    for row in wb["Session1_taskorder"].iter_rows(min_row=2, values_only=True):
        pid, mvc, nback = (row + (None, None, None))[:3]
        if not pid:
            continue
        physical = [f"{v}MVC" for v in ints(mvc)]
        cognitive = [f"{v}-back" for v in ints(nback)]
        orders.setdefault(str(pid).strip(), {})["Session 1"] = physical + cognitive

    for row in wb["Session2_taskorder"].iter_rows(min_row=2, values_only=True):
        pid, order = (row + (None, None))[:2]
        if not pid:
            continue
        tasks = re.findall(r"\d-back_\d+MVC", str(order or ""))
        orders.setdefault(str(pid).strip(), {})["Session 2"] = tasks

    out = Path(__file__).parent / "task_orders.json"
    out.write_text(json.dumps(orders, indent=1))
    print(f"Wrote {len(orders)} participants to {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "Measurement.xlsx")
