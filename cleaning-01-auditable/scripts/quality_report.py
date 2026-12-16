#!/usr/bin/env python3
"""quality_report.py -- recompute a field-level quality report from the ACTUAL table.

This makes the report numbers provably equal to the cleaned table: the report
is computed from the same rows that are written to disk, never typed by hand.

Usage:
  python3 quality_report.py --table /app/output/tables/table1.json \
      --rules /app/work/rules_table1.json --out /app/output/quality/table1.json

--table accepts either a JSON list of row objects, or an object containing
"rows" / "data" / "records" (list of dicts), or a CSV path.
--rules schema (JSON):
  {
    "columns": {"col": {"type": "number"|"string", "missing_tokens": [...],
                         "min": 0, "max": 100, "lod_is_missing": true,
                         "allowed": [...], "unit": "mg/L"}},
    "key_columns": ["sample_id"]
  }
If --rules is omitted, every column gets type inference (number if all
non-missing values parse as numbers, else string) with no bounds.

Exit code is 0 even when issues are found: the report itself is the deliverable.
"""
import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dataclean import (D, parse_number, is_missing_token, quality_stats,  # noqa: E402
                       write_json, _to_jsonable)


def load_rows(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    with open(path, "r", encoding="utf-8-sig") as f:
        obj = json.load(f, parse_float=D)
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        # look for the first list-of-dicts at common keys or anywhere top-level
        for k in ("rows", "data", "records", "table", "cleaned", "values"):
            if isinstance(obj.get(k), list) and (not obj[k] or isinstance(obj[k][0], dict)):
                return obj[k]
        for v in obj.values():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return v
    raise ValueError("cannot locate a list of row objects in %s" % path)


def infer_rules(rows):
    cols = {}
    names = []
    for r in rows[:200]:
        for k in r:
            if k not in names:
                names.append(k)
    for c in names:
        vals = [r.get(c) for r in rows if r.get(c) not in (None, "")]
        num = 0
        nonmissing = 0
        for v in vals[:500]:
            if is_missing_token(v):
                continue
            nonmissing += 1
            if parse_number(v)["value"] is not None:
                num += 1
        typ = "number" if nonmissing and num == nonmissing else "string"
        cols[c] = {"type": typ}
    return {"columns": cols}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--rules", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--key", default=None, help="comma-separated key columns override")
    ap.add_argument("--label", default=None, help="table label to embed in report")
    args = ap.parse_args()
    rows = load_rows(args.table)
    if args.rules and os.path.isfile(args.rules):
        rules = json.load(open(args.rules, "r", encoding="utf-8-sig"))
    else:
        rules = infer_rules(rows)
    if args.key:
        rules["key_columns"] = [k.strip() for k in args.key.split(",") if k.strip()]
    rep = quality_stats(rows, rules)
    rep["source_table"] = args.table
    rep["table_label"] = args.label or os.path.splitext(os.path.basename(args.table))[0]
    rep["derivation"] = "recomputed directly from the table rows written to disk"
    write_json(args.out, rep)
    print(json.dumps({"out": args.out, "totals": _to_jsonable(rep["totals"])},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
