#!/usr/bin/env python3
"""inspect_case.py -- navigation aid for /input/case.json.

Prints a compact structural map of the case without hiding the fact that the
agent must still read the actual narrative fields (dictionary, workorder, QC
rules, output_contract) in full. Writes schema.txt / schema.json for evidence.

Usage:
  python3 inspect_case.py --case /input/case.json --out /app/work
"""
import argparse
import json
import os
import sys

KEY_HINT = ("workorder", "work_order", "order", "dictionary", "dict",
            "rule", "unit", "missing", "quality", "qc", "contract",
            "fault", "encod", "duplicate", "dedup", "clean", "output",
            "deliver", "schema", "spec", "instruction", "notice", "note")

TEXT_HINT = ("title", "description", "question", "prompt", "note", "notice",
             "workorder", "work_order", "instruction", "narrative", "context")


def trunc(v, n=90):
    if isinstance(v, str):
        v = v.replace("\n", "\\n")
        return v if len(v) <= n else v[:n] + "…"
    return v


def summarize(obj, path="", lines=None, deep_tables=None, depth=0):
    if lines is None:
        lines = []
    if deep_tables is None:
        deep_tables = []
    pad = "  " * depth
    if isinstance(obj, dict):
        keys = list(obj.keys())
        non_table = [k for k in keys if not (isinstance(obj[k], (list, dict)) and not _is_scalar_dict(obj[k]))]
        lines.append(f"{pad}{path or '$'} : dict ({len(keys)} keys) {['%s' % k for k in keys[:30]]}")
        for k in keys:
            v = obj[k]
            p = f"{path}.{k}" if path else k
            kl = str(k).lower()
            if isinstance(v, list):
                if v and all(isinstance(x, dict) for x in v):
                    cols = []
                    for x in v[:50]:
                        for c in x:
                            if c not in cols:
                                cols.append(c)
                    lines.append(f"{pad}  {p} : TABLE list[{len(v)}] columns={cols[:40]}")
                    for i, x in enumerate(v[:2]):
                        lines.append(f"{pad}    row[{i}] = " + json.dumps(x, ensure_ascii=False)[:400])
                    deep_tables.append({"path": p, "n_rows": len(v), "columns": cols})
                else:
                    preview = [trunc(x, 100) for x in v[:5]]
                    lines.append(f"{pad}  {p} : list[{len(v)}] {preview}")
            elif isinstance(v, dict):
                if _is_scalar_dict(v):
                    lines.append(f"{pad}  {p} : dict({len(v)}) {json.dumps({kk: trunc(vv, 70) for kk, vv in list(v.items())[:12]}, ensure_ascii=False)[:500]}")
                else:
                    summarize(v, p, lines, deep_tables, depth + 1)
            else:
                hint = " <-- READ IN FULL" if any(h in kl for h in KEY_HINT) else ""
                lines.append(f"{pad}  {p} : {type(v).__name__} = {trunc(v, 300)}{hint}")
    elif isinstance(obj, list):
        lines.append(f"{pad}{path} : list[{len(obj)}] first={trunc(obj[:2], 200) if len(obj) <= 5 else trunc(obj[0], 200)}")
    else:
        lines.append(f"{pad}{path} : {type(obj).__name__} = {trunc(obj, 300)}")
    return lines, deep_tables


def _is_scalar_dict(d):
    if not isinstance(d, dict):
        return False
    return all(not isinstance(v, (list, dict)) for v in d.values())


def find_paths(obj, hint=KEY_HINT, path="", hits=None):
    if hits is None:
        hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else str(k)
            if any(h in str(k).lower() for h in hint):
                hits.append((p, type(v).__name__, len(v) if isinstance(v, (list, dict, str)) else None))
            find_paths(v, hint, p, hits)
    elif isinstance(obj, list) and len(obj) <= 200:
        for i, v in enumerate(obj):
            if isinstance(v, (dict, list)):
                find_paths(v, hint, f"{path}[{i}]", hits)
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--out", default="/app/work")
    ap.add_argument("--max-text", type=int, default=12000,
                    help="print up to N chars of narrative/workorder-ish strings")
    args = ap.parse_args()
    if not os.path.exists(args.case):
        print("CASE_NOT_FOUND:", args.case)
        return 2
    case = json.load(open(args.case, "r", encoding="utf-8-sig"))
    os.makedirs(args.out, exist_ok=True)
    lines, tables = summarize(case)
    text = "\n".join(lines)
    print(text)
    print("\n== TABLES DETECTED ==")
    for t in tables:
        print(f"  {t['path']}: {t['n_rows']} rows, cols={t['columns']}")
    print("\n== KEY PATH HINTS (read these in full from the file) ==")
    for p, typ, n in find_paths(case):
        print(f"  {p} ({typ}{', len=' + str(n) if n is not None else ''})")
    # narrative dumps: anything whose key suggests narrative/spec text
    dumps = []
    def walk(o, p=""):
        if isinstance(o, dict):
            for k, v in o.items():
                pp = f"{p}.{k}" if p else str(k)
                if isinstance(v, str) and any(h in str(k).lower() for h in TEXT_HINT) and len(v) > 60:
                    dumps.append((pp, v))
                walk(v, pp)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                if isinstance(v, (dict, list)):
                    walk(v, f"{p}[{i}]")
    walk(case)
    if dumps:
        print("\n== NARRATIVE / SPEC TEXT DUMP (still verify against the raw file) ==")
        for p, v in dumps:
            print(f"\n--- {p} ---\n{v[:args.max_text]}")
    with open(os.path.join(args.out, "schema.txt"), "w", encoding="utf-8") as f:
        f.write(text + "\n")
        for p, v in dumps:
            f.write(f"\n--- {p} ---\n{v}\n")
    mapping = {t["path"]: {"n_rows": t["n_rows"], "columns": t["columns"]} for t in tables}
    with open(os.path.join(args.out, "schema.json"), "w", encoding="utf-8") as f:
        json.dump({"tables": mapping, "key_paths": [p for p, _, _ in find_paths(case)]},
                  f, ensure_ascii=False, indent=2)
    print("\nWROTE", os.path.join(args.out, "schema.txt"), os.path.join(args.out, "schema.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
