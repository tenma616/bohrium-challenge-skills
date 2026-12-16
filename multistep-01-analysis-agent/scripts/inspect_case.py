"""inspect_case.py — read /input, case.json and data files; write inspect.json.

Pure stdlib. Never exits non-zero on missing optional modules; records honest status.
Usage:
    python inspect_case.py --input-dir /input --case /input/case.json --out /app/output/inspect.json
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import os
import sqlite3
import sys

MODULES = ["numpy", "pandas", "scipy", "matplotlib", "PIL", "openpyxl", "statsmodels", "sqlite3"]
TEXT_EXT = {".md", ".txt", ".csv", ".tsv", ".json", ".yaml", ".yml", ".sql", ".py"}
BINARY_EXT = {".xlsx", ".xls", ".parquet", ".db", ".sqlite", ".sqlite3", ".zip", ".gz"}


def probe_modules() -> dict:
    out = {}
    for m in MODULES:
        try:
            out[m] = importlib.util.find_spec(m) is not None
        except Exception:
            out[m] = False
    return out


def sniff_text(path: str, max_chars: int = 1200) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read(max_chars)
    except Exception as exc:
        return "<unreadable: %s>" % exc


def table_preview(path: str, max_rows: int = 16) -> dict:
    rec = {"path": path, "size_bytes": os.path.getsize(path) if os.path.exists(path) else None}
    ext = os.path.splitext(path)[1].lower()
    if ext in (".csv", ".tsv"):
        delim = "\t" if ext == ".tsv" else ","
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as fh:
                sample = fh.read(4096)
                fh.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
                    delim = dialect.delimiter
                except Exception:
                    pass
                reader = csv.reader(fh, delimiter=delim)
                header = next(reader, [])
                rows = []
                n = 0
                for row in reader:
                    n += 1
                    if len(rows) < max_rows:
                        rows.append(row)
            rec.update({"format": "delimited", "delimiter": delim, "columns": header,
                        "n_rows": n, "n_cols": len(header), "sample_rows": rows})
        except Exception as exc:
            rec["error"] = str(exc)
    elif ext in (".db", ".sqlite", ".sqlite3"):
        try:
            con = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
            cur = con.cursor()
            tables = [r[0] for r in cur.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table','view') ORDER BY name")]
            details = {}
            for t in tables[:20]:
                try:
                    cols = [c[1] for c in cur.execute('PRAGMA table_info("%s")' % t.replace('"', '""'))]
                    cnt = cur.execute('SELECT COUNT(*) FROM "%s"' % t.replace('"', '""')).fetchone()[0]
                    details[t] = {"columns": cols, "n_rows": cnt}
                except Exception as exc:
                    details[t] = {"error": str(exc)}
            con.close()
            rec.update({"format": "sqlite", "tables": details})
        except Exception as exc:
            rec["error"] = str(exc)
    elif ext == ".json":
        try:
            with open(path, "r", encoding="utf-8") as fh:
                obj = json.load(fh)
            rec.update({"format": "json", "type": type(obj).__name__,
                        "keys": list(obj.keys())[:40] if isinstance(obj, dict) else None,
                        "length": len(obj) if hasattr(obj, "__len__") else None})
        except Exception as exc:
            rec["error"] = str(exc)
    elif ext in (".xlsx", ".xls"):
        try:
            import pandas as pd  # optional
            xl = pd.ExcelFile(path)
            sheets = {}
            for s in xl.sheet_names[:10]:
                df = xl.parse(s)
                sheets[s] = {"columns": [str(c) for c in df.columns], "n_rows": int(len(df))}
            rec.update({"format": "excel", "sheets": sheets})
        except Exception as exc:
            rec.update({"format": "excel", "error": "cannot read without pandas/openpyxl: %s" % exc})
    else:
        rec["format"] = "other"
        if ext in TEXT_EXT:
            rec["head"] = sniff_text(path, 800)
    return rec


def scan_inputs(input_dir: str) -> list:
    items = []
    if not os.path.isdir(input_dir):
        return items
    for base, dirs, names in os.walk(input_dir):
        dirs.sort()
        for n in sorted(names):
            full = os.path.join(base, n)
            rel = os.path.relpath(full, input_dir).replace(os.sep, "/")
            items.append({"rel": rel, "path": full, "ext": os.path.splitext(n)[1].lower()})
    return items


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input-dir", default="/input")
    ap.add_argument("--case", default=None, help="path to case.json (default <input-dir>/case.json)")
    ap.add_argument("--out", default="/app/output/inspect.json")
    args = ap.parse_args()
    out = {
        "input_dir": args.input_dir,
        "case_path": args.case or os.path.join(args.input_dir, "case.json"),
        "modules": probe_modules(),
        "files": [],
        "case": None,
        "warnings": [],
        "errors": [],
    }
    try:
        items = scan_inputs(args.input_dir)
        out["n_files"] = len(items)
        tables = {}
        for it in items:
            entry = {"rel": it["rel"], "ext": it["ext"],
                     "size_bytes": os.path.getsize(it["path"])}
            if it["ext"] in (".csv", ".tsv", ".db", ".sqlite", ".sqlite3", ".xlsx", ".json"):
                tables[it["rel"]] = table_preview(it["path"])
            out["files"].append(entry)
        out["tables"] = tables
    except Exception as exc:
        out["errors"].append("scan failed: %s" % exc)

    cpath = out["case_path"]
    case = None
    if os.path.exists(cpath):
        try:
            with open(cpath, "r", encoding="utf-8") as fh:
                case = json.load(fh)
            out["case"] = case
        except Exception as exc:
            out["errors"].append("case.json unreadable: %s" % exc)
    else:
        out["warnings"].append("case.json not found at %s" % cpath)

    if isinstance(case, dict):
        out["case_id"] = case.get("case_id")
        oc = case.get("output_contract")
        out["output_contract"] = oc
        if isinstance(oc, dict):
            out["required_keys"] = list(oc.keys())
        elif isinstance(oc, list):
            out["required_keys"] = [str(x) for x in oc]
        else:
            out["required_keys"] = []
        out["case_json_keys"] = list(case.keys())
    else:
        out["case_id"] = None
        out["required_keys"] = []

    tpath = os.path.join(args.input_dir, "task.md")
    if os.path.exists(tpath):
        out["task_md"] = sniff_text(tpath, 2500)
    else:
        out["warnings"].append("task.md not found in %s" % args.input_dir)

    out["available_optional_libs"] = {
        k: v for k, v in out["modules"].items() if v and k not in ("sqlite3",)
    }
    out["missing_optional_libs"] = [
        k for k, v in out["modules"].items() if not v
    ]
    try:
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=2)
    except Exception as exc:
        print("WARNING: could not write inspect.json: %s" % exc)
    print("case_id=%s files=%d tables=%d missing_libs=%s" % (
        out.get("case_id"), out.get("n_files", 0), len(out.get("tables", {})),
        ",".join(out["missing_optional_libs"]) or "none"))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # never let inspect crash the harness
        print("inspect_case fatal (non-fatal):", exc)
        sys.exit(0)
