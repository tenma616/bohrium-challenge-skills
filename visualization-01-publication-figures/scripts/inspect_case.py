#!/usr/bin/env python3
"""Inspect the runtime /input (case.json + materials) before doing any viz work.

Pure stdlib. Never raises out of main: writes an inspect.json and returns 0
whenever possible so a partial deliverable is preserved.

Usage:
  python inspect_case.py [--input-dir /input] [--case /input/case.json] [--out /app/output/inspect.json]
"""
import argparse, csv, json, os, sqlite3, sys, traceback

TEXT_EXT = {".json", ".md", ".txt", ".csv", ".tsv", ".xml", ".yaml", ".yml", ".py", ".r", ".tex"}
BIN_EXT = {".png", ".jpg", ".jpeg", ".pdf", ".xlsx", ".xls", ".docx", ".pptx", ".db", ".sqlite", ".sqlite3", ".zip", ".svg"}


def sniff_head(path, n=3):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return [line.rstrip("\n")[:300] for _, line in zip(range(n), fh)]
    except Exception as exc:  # noqa: BLE001
        return ["<unreadable: %s>" % exc]


def scan_dir(input_dir, out_dir):
    out_real = os.path.realpath(out_dir) if out_dir else None
    files = []
    for base, dirs, names in os.walk(input_dir):
        dirs[:] = [d for d in dirs if d not in {".git", "__pycache__"}]
        if out_real and os.path.realpath(base).startswith(out_real):
            continue
        for n in sorted(names):
            full = os.path.join(base, n)
            rel = os.path.relpath(full, input_dir).replace(os.sep, "/")
            ext = os.path.splitext(n)[1].lower()
            item = {"path": rel, "bytes": os.path.getsize(full), "ext": ext,
                    "kind": "dir" if os.path.isdir(full) else ("text" if ext in TEXT_EXT else
                             "binary" if ext in BIN_EXT or ext not in TEXT_EXT else "other")}
            if ext in {".json", ".md", ".txt", ".csv", ".tsv", ".xml", ".yaml", ".yml", ".py", ".tex"} and item["bytes"] <= 400000:
                item["head"] = sniff_head(full)
            if ext in {".db", ".sqlite", ".sqlite3"}:
                item["sqlite_tables"] = sqlite_tables(full)
            files.append(item)
    return files


def sqlite_tables(path):
    tables = {}
    try:
        con = sqlite3.connect("file:%s?mode=ro" % path.replace("?", "%3f"), uri=True)
        cur = con.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        for (name,) in cur.fetchall():
            try:
                cur.execute("PRAGMA table_info(%s)" % ('"' + name.replace('"', '""') + '"'))
                cols = [(r[1], r[2]) for r in cur.fetchall()]
                cur.execute("SELECT COUNT(*) FROM %s" % ('"' + name.replace('"', '""') + '"'))
                cnt = cur.fetchone()[0]
                cur.execute("SELECT * FROM %s LIMIT 3" % ('"' + name.replace('"', '""') + '"'))
                rows = [list(map(lambda v: v if isinstance(v, (int, float, str, type(None))) else str(v), r)) for r in cur.fetchall()]
                tables[name] = {"columns": cols, "rows": cnt, "sample": rows}
            except Exception as exc:  # noqa: BLE001
                tables[name] = {"error": str(exc)}
        con.close()
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    return tables


def summarize_case(case):
    out = {"type": type(case).__name__}
    if isinstance(case, dict):
        out["keys"] = list(case.keys())
        for k in ("case_id", "id", "title", "task", "instruction", "description", "dataset", "dataset_source", "analysis_goal", "data_dictionary", "output_contract", "constraints", "requirements", "figure_requirements", "export_spec", "target_journal", "columns"):
            if k in case:
                v = case[k]
                out[k] = v if isinstance(v, (dict, list)) else str(v)[:1500]
        # truncate long nested strings
        if "output_contract" in case and isinstance(case["output_contract"], dict):
            out["output_contract_keys"] = list(case["output_contract"].keys())
            out["output_contract"] = case["output_contract"]
    elif isinstance(case, list):
        out["length"] = len(case)
        out["first"] = case[0] if case else None
    else:
        out["preview"] = str(case)[:1500]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Inspect runtime /input for a visualization case")
    ap.add_argument("--input-dir", default=os.environ.get("VIZ_INPUT_DIR", "/input"))
    ap.add_argument("--case", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    out_dir = os.path.dirname(args.out) if args.out else "/app/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
    except Exception:  # noqa: BLE001
        out_dir = "."
    out_path = args.out or os.path.join(out_dir, "inspect.json")
    report = {"status": "ok", "input_dir": args.input_dir, "warnings": [], "errors": []}
    case = None
    case_path = args.case
    if case_path is None:
        for cand in ("/input/case.json", os.path.join(args.input_dir, "case.json"), "case.json"):
            if os.path.isfile(cand):
                case_path = cand
                break
    if case_path and os.path.isfile(case_path):
        try:
            with open(case_path, "r", encoding="utf-8") as fh:
                case = json.load(fh)
            report["case_path"] = case_path
            report["case"] = summarize_case(case)
        except Exception as exc:  # noqa: BLE001
            report["errors"].append("case.json unreadable: %s" % exc)
    else:
        report["warnings"].append("case.json not found; only directory scan performed")
    if os.path.isdir(args.input_dir):
        report["files"] = scan_dir(args.input_dir, out_dir)
    else:
        report["warnings"].append("input dir missing: %s" % args.input_dir)
    report["environment"] = {}
    for mod in ("numpy", "pandas", "scipy", "matplotlib", "PIL", "seaborn", "statsmodels", "sqlite3"):
        try:
            __import__(mod)
            report["environment"][mod] = True
        except Exception:  # noqa: BLE001
            report["environment"][mod] = False
    try:
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2, default=str)
        print("inspect written:", out_path, "files:", len(report.get("files", [])), "warnings:", len(report["warnings"]))
    except Exception as exc:  # noqa: BLE001
        print("could not write inspect.json:", exc)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(0)
