#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""inspect_case.py — read-only reconnaissance of /input for the statistics Skill.

Tells the agent what actually exists BEFORE any analysis: case.json keys, the
output_contract field names, every input file with detected type, and for tables
(SQLite database / CSV / TSV / JSON / XLSX) the schema and first rows. Never
writes into /input, never guesses hidden data.

Usage:
    python inspect_case.py                       # defaults: /input/case.json, /input
    python inspect_case.py --case <case.json> --input-dir <dir>
    python inspect_case.py --case examples/example_case.json --input-dir examples --out work/inspect.json

Exit codes: 0 = inspected (even if partial), 2 = case.json unreadable.
"""
from __future__ import annotations
import argparse
import csv
import io
import json
import os
import re
import sqlite3
import sys
import zipfile


META_KEYS = {"case_id", "id", "task", "title", "description", "prompt", "note", "notes"}


def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def _walk(obj, out, path="$", depth=0):
    """Collect candidate contract fields from every nested output_contract block."""
    if depth > 12:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = "%s.%s" % (path, k)
            kl = str(k).lower()
            if "output_contract" in kl or kl in ("outputcontract", "contract"):
                for f in contract_fields_from_value(v):
                    if f not in out["fields"]:
                        out["fields"].append(f)
                out["blocks"].append({"path": p, "kind": type(v).__name__,
                                      "keys_or_len": list(v.keys())[:40] if isinstance(v, dict)
                                      else (len(v) if isinstance(v, list) else str(v)[:120])})
            _walk(v, out, p, depth + 1)
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:50]):
            _walk(v, out, "%s[%d]" % (path, i), depth + 1)


def contract_fields_from_value(v):
    """Extract likely output field names from an output_contract block of unknown shape."""
    names = []
    if isinstance(v, str):
        # free text: pull backticked tokens and snake_case-looking tokens
        names += re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", v)
        names += re.findall(r"\b([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\b", v)
    elif isinstance(v, list):
        for item in v:
            if isinstance(item, str):
                tok = item.strip()
                if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", tok):
                    names.append(tok)
            elif isinstance(item, dict):
                for key in ("name", "field", "key", "id", "output", "output_name"):
                    if isinstance(item.get(key), str):
                        names.append(item[key])
                        break
    elif isinstance(v, dict):
        for key in ("fields", "required", "outputs", "properties", "schema"):
            if key in v and key not in ("schema",):
                for n in contract_fields_from_value(v[key]):
                    names.append(n)
        if not names:
            # maybe the dict IS the field->description mapping
            skip = {"type", "description", "version", "notes", "note", "format", "title"}
            for k, val in v.items():
                if str(k).lower() in skip:
                    continue
                if isinstance(val, (str, dict, list)):
                    names.append(str(k))
    seen, res = set(), []
    for n in names:
        if n and n.lower() not in skip_words() and n not in seen:
            seen.add(n)
            res.append(n)
    return res


def skip_words():
    return {"case_id", "status", "result", "output", "json", "the", "and", "for", "with",
            "must", "include", "contain", "be", "a", "an", "or", "to", "of", "all", "in"}


def contract_fields(case):
    out = {"fields": [], "blocks": []}
    _walk(case, out)
    # always required by the Playground task contract
    for must in ("case_id",):
        if must not in out["fields"]:
            out["fields"].insert(0, must)
    return out


def sniff_type(path):
    try:
        with open(path, "rb") as fh:
            head = fh.read(16)
    except OSError:
        return "unreadable"
    if head.startswith(b"SQLite format 3\x00"):
        return "sqlite"
    if head.startswith(b"PK\x03\x04"):
        return "zip-xlsx"
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.lstrip().startswith(b"\x89PNG"):
        return "png"
    try:
        with open(path, "rb") as fh:
            sample = fh.read(4096)
        text = sample.decode("utf-8")
        stripped = text.lstrip()
        if stripped[:1] in "[{":
            return "json"
        return "text"
    except UnicodeDecodeError:
        return "binary"


def inspect_sqlite(path, max_rows=3):
    info = {"type": "sqlite", "tables": {}}
    try:
        uri = "file:%s?mode=ro" % path.replace("\\", "/").replace("?", "%3F").replace("#", "%23")
        con = sqlite3.connect(uri, uri=True)
        cur = con.cursor()
        tabs = [r[0] for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view') ORDER BY name")]
        for t in tabs:
            cols = [dict(name=r[1], type=r[2], notnull=bool(r[3]), pk=bool(r[5]))
                    for r in cur.execute('PRAGMA table_info("%s")' % t.replace('"', '""'))]
            n = cur.execute('SELECT COUNT(*) FROM "%s"' % t.replace('"', '""')).fetchone()[0]
            rows = cur.execute('SELECT * FROM "%s" LIMIT ?' % t.replace('"', '""'),
                               (max_rows,)).fetchall()
            info["tables"][t] = {"columns": cols, "row_count": n,
                                 "sample_rows": [list(r) for r in rows]}
        con.close()
    except Exception as e:  # noqa: BLE001
        info["error"] = "%s: %s" % (type(e).__name__, e)
    return info


def inspect_csv(path, max_rows=3):
    info = {"type": "csv/tsv", "path": path}
    try:
        raw = open(path, "r", encoding="utf-8-sig", newline="").read(200000)
        sample = raw[:5000]
        delim = "\t" if sample.count("\t") > sample.count(",") else ","
        if sample.count(";") > sample.count(",") and delim == ",":
            delim = ";"
        rd = csv.reader(io.StringIO(raw), delimiter=delim)
        rows = [r for r in rd]
        header = rows[0] if rows else []
        info.update({"delimiter": delim, "n_columns": len(header), "columns": header,
                     "n_rows_scanned": max(0, len(rows) - 1),
                     "sample_rows": rows[1:1 + max_rows], "truncated_scan": len(raw) >= 200000})
    except Exception as e:  # noqa: BLE001
        info["error"] = "%s: %s" % (type(e).__name__, e)
    return info


def inspect_json_table(path, max_rows=3, max_bytes=200000):
    info = {"type": "json", "path": path}
    try:
        data = load_json(path)
        if isinstance(data, list):
            info["top_kind"] = "list"
            info["len"] = len(data)
            info["sample_rows"] = data[:max_rows]
            if data and isinstance(data[0], dict):
                info["columns"] = list(data[0].keys())
        elif isinstance(data, dict):
            info["top_keys"] = list(data.keys())[:40]
            for k in ("rows", "data", "records", "samples"):
                if isinstance(data.get(k), list):
                    info["table_key"] = k
                    info["len"] = len(data[k])
                    info["sample_rows"] = data[k][:max_rows]
                    if data[k] and isinstance(data[k][0], dict):
                        info["columns"] = list(data[k][0].keys())
                    break
            if isinstance(data.get("columns"), dict):
                info["table_key"] = "columns"
                info["columns"] = list(data["columns"].keys())
                info["len"] = max((len(v) for v in data["columns"].values() if isinstance(v, list)),
                                  default=0)
    except Exception as e:  # noqa: BLE001
        info["error"] = "%s: %s" % (type(e).__name__, e)
    return info


def inspect_xlsx(path, max_rows=3):
    info = {"type": "xlsx", "path": path, "sheets": []}
    try:
        import re as _re
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            shared = []
            if "xl/sharedStrings.xml" in names:
                sx = z.read("xl/sharedStrings.xml").decode("utf-8", "replace")
                shared = [_strip_tags(m) for m in _re.findall(r"<si>(.*?)</si>", sx, _re.S)]
            sheet_files = [n for n in names if n.startswith("xl/worksheets/sheet")]
            for sf in sheet_files[:5]:
                xml = z.read(sf).decode("utf-8", "replace")
                rows = []
                for rm in _re.findall(r"<row[^>]*>(.*?)</row>", xml, _re.S)[:max_rows + 1]:
                    row = []
                    for cm in _re.findall(r"<c[^>]*?(?:/>|>.*?</c>)", rm, _re.S):
                        t = _re.search(r't="([^"]+)"', cm)
                        vm = _re.search(r"<v>(.*?)</v>", cm, _re.S)
                        val = vm.group(1) if vm else ""
                        if t and t.group(1) == "s" and val.isdigit() and int(val) < len(shared):
                            val = shared[int(val)]
                        elif t and t.group(1) == "inlineStr":
                            val = "".join(_re.findall(r"<t[^>]*>(.*?)</t>", cm, _re.S))
                        row.append(val)
                    rows.append(row)
                info["sheets"].append({"file": sf, "header": rows[0] if rows else [],
                                       "sample_rows": rows[1:]})
    except Exception as e:  # noqa: BLE001
        info["error"] = "%s: %s" % (type(e).__name__, e)
    return info


def _strip_tags(s):
    import html
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def inspect_file(path, max_rows=3):
    t = sniff_type(path)
    base = {"path": path, "size_bytes": os.path.getsize(path) if os.path.exists(path) else None,
            "detected": t}
    if t == "sqlite":
        base.update(inspect_sqlite(path, max_rows))
    elif t in ("text",):
        if path.lower().endswith((".json",)):
            base.update(inspect_json_table(path, max_rows))
        elif path.lower().endswith((".csv", ".tsv", ".txt")):
            # only treat txt as table if it looks comma/tab separated with a header line
            try:
                first = open(path, "r", encoding="utf-8-sig").readline()
            except Exception:  # noqa: BLE001
                first = ""
            if ("," in first or "\t" in first) and path.lower().endswith((".csv", ".tsv")):
                base.update(inspect_csv(path, max_rows))
            else:
                base["preview"] = open(path, "r", encoding="utf-8", errors="replace").read(300)
        else:
            base["preview"] = open(path, "r", encoding="utf-8", errors="replace").read(300)
    elif t == "json":
        base.update(inspect_json_table(path, max_rows))
    elif t == "zip-xlsx":
        base.update(inspect_xlsx(path, max_rows))
    return base


def inspect_inputs(input_dir, max_files=60):
    files = []
    if not os.path.isdir(input_dir):
        return files
    for root, dirs, names in os.walk(input_dir):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git")]
        for n in sorted(names):
            files.append(os.path.join(root, n))
            if len(files) >= max_files:
                break
        if len(files) >= max_files:
            break
    return [inspect_file(p) for p in files]


def inspect_case(case_path, input_dir=None):
    out = {"case_path": case_path, "input_dir": input_dir or os.path.dirname(case_path) or ".",
           "task_md": None, "case_loaded": False}
    try:
        case = load_json(case_path)
        out["case_loaded"] = True
    except Exception as e:  # noqa: BLE001
        out["case_error"] = "%s: %s" % (type(e).__name__, e)
        case = None
    if case is not None:
        out["top_level_keys"] = list(case.keys()) if isinstance(case, dict) else "list(%d)" % len(case)
        out["case_id"] = (case.get("case_id") or case.get("id")) if isinstance(case, dict) else None
        cf = contract_fields(case)
        out["output_contract_fields"] = cf["fields"]
        out["output_contract_blocks"] = cf["blocks"]
        # capture the task prompt/case description for the agent (never assume it is absent)
        for k in ("task", "prompt", "task_prompt", "description", "instructions"):
            if isinstance(case, dict) and isinstance(case.get(k), str):
                out["prompt_field"] = k
                out["prompt_preview"] = case[k][:2000]
                break
        if isinstance(case, dict):
            out["non_meta_keys"] = [k for k in case.keys() if k not in META_KEYS][:40]
    tpath = os.path.join(out["input_dir"], "task.md")
    if os.path.isfile(tpath):
        try:
            out["task_md"] = os.path.abspath(tpath)
            out["task_md_preview"] = open(tpath, "r", encoding="utf-8", errors="replace").read(3000)
        except Exception as e:  # noqa: BLE001
            out["task_md_error"] = str(e)
    out["input_files"] = inspect_inputs(out["input_dir"])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--input-dir", default="/input")
    ap.add_argument("--out", default=None, help="optional path to write the JSON report")
    args = ap.parse_args(argv)
    try:
        report = inspect_case(args.case, args.input_dir)
    except Exception as e:  # noqa: BLE001
        report = {"case_path": args.case, "case_loaded": False,
                  "case_error": "%s: %s" % (type(e).__name__, e)}
    txt = json.dumps(report, ensure_ascii=False, indent=2, default=str)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(txt)
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
