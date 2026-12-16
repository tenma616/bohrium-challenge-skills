"""verify_result.py — validate a finished result.json against case.json and the output dir.

Checks:
  1. result.json exists and is valid JSON (dict)
  2. case_id present and equals case.json's case_id (when available)
  3. every output_contract key present at top level
  4. status in {ok, partial, failed} (honest status)
  5. sources / uncertainty / changes present
  6. local file references exist and are non-empty
  7. no unfilled string placeholders (TBD, TODO, <...>, placeholder, null in required scalar keys)
  8. optional: all numeric values are finite JSON (no NaN/Infinity tokens in raw text)

Exit 0 by default; --strict exits 2 on failure. Never crashes with a traceback:
top-level exceptions are caught and reported as JSON.

Usage:
    python verify_result.py --result /app/output/result.json --case /input/case.json --output-dir /app/output
    python verify_result.py --result r.json --case c.json --strict
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

PLACEHOLDER_RE = re.compile(r"^\s*(tbd|todo|to be determined|placeholder|<[^>]*>|xx+|n/?a)\s*$", re.I)


def load_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        raw = fh.read()
    return raw, json.loads(raw)


def contract_keys(case):
    if not isinstance(case, dict):
        return []
    oc = case.get("output_contract")
    if isinstance(oc, dict):
        return [str(k) for k in oc.keys()]
    if isinstance(oc, list):
        return [str(k) for k in oc]
    return []


def result_case_id(case):
    if not isinstance(case, dict):
        return None
    for k in ("case_id", "id", "caseId"):
        if case.get(k) is not None:
            return case[k]
    return None


def walk_placeholders(obj, path="", out=None):
    if out is None:
        out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            walk_placeholders(v, "%s.%s" % (path, k) if path else k, out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            walk_placeholders(v, "%s[%d]" % (path, i), out)
    elif isinstance(obj, str) and PLACEHOLDER_RE.match(obj):
        out.append(path)
    return out


PATH_KEYS = ("path", "report_path", "figure", "figures", "output", "file", "output_path",
             "clean_path", "figure_path")
FILE_EXT = (".csv", ".svg", ".md", ".json", ".txt")


def _is_file_ref(v):
    return isinstance(v, str) and v.lower().endswith(FILE_EXT) and ("/" in v or "\\" in v)


def check_paths(obj, path="", out=None):
    if out is None:
        out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            key_path = path + "." + k if path else k
            if k in PATH_KEYS:
                if isinstance(v, str) and v.strip() and ("/" in v or "\\" in v or "." in v):
                    out.append((key_path, v))
                elif isinstance(v, list):
                    for i, x in enumerate(v):
                        if _is_file_ref(x):
                            out.append(("%s[%d]" % (key_path, i), x))
            elif _is_file_ref(v):
                out.append((key_path, v))
            if isinstance(v, (dict, list)):
                check_paths(v, key_path, out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if _is_file_ref(v):
                out.append(("%s[%d]" % (path, i), v))
            elif isinstance(v, (dict, list)):
                check_paths(v, "%s[%d]" % (path, i), out)
    return out


def verify(result_path, case_path, output_dir, strict_size=True):
    problems, warnings = [], []
    out = {"result_path": result_path, "case_path": case_path, "checks": {}, "problems": problems,
           "warnings": warnings, "ok": False}
    if not os.path.exists(result_path):
        problems.append("result.json not found: %s" % result_path)
        out["checks"]["exists"] = False
        return out
    out["checks"]["exists"] = True
    try:
        raw, res = load_json(result_path)
    except Exception as exc:
        problems.append("result.json invalid JSON: %s" % exc)
        out["checks"]["valid_json"] = False
        return out
    out["checks"]["valid_json"] = True
    if not isinstance(res, dict):
        problems.append("result.json root is not an object")
        return out
    # NaN/Inf raw tokens
    if re.search(r"(?<![A-Za-z])(NaN|Infinity|-Infinity)(?![A-Za-z])", raw):
        warnings.append("result.json contains non-standard JSON tokens NaN/Infinity; use null instead")
    case = None
    if case_path and os.path.exists(case_path):
        try:
            _, case = load_json(case_path)
            out["checks"]["case_json"] = True
        except Exception as exc:
            warnings.append("case.json unreadable: %s" % exc)
            out["checks"]["case_json"] = False
    else:
        warnings.append("case.json not provided/found; contract checks skipped")
        out["checks"]["case_json"] = False
    # case_id
    cid = res.get("case_id")
    if cid is None:
        problems.append("case_id missing in result.json")
    elif case is not None:
        expected = result_case_id(case)
        if expected is not None and str(expected) != str(cid):
            problems.append("case_id mismatch: result=%r case=%r" % (cid, expected))
        elif expected is not None:
            out["checks"]["case_id_match"] = True
    # contract keys
    if case is not None:
        keys = contract_keys(case)
        out["checks"]["required_keys"] = keys
        missing = [k for k in keys if k not in res]
        if missing:
            problems.append("missing output_contract keys at top level: %s" % ", ".join(missing))
        nulls = [k for k in keys if k in res and res[k] is None]
        if nulls:
            problems.append("output_contract keys present but null: %s" % ", ".join(nulls))
        out["checks"]["missing_keys"] = missing
        out["checks"]["null_keys"] = nulls
    else:
        keys = list(res.keys())
    # status
    status = res.get("status")
    if status not in ("ok", "partial", "failed"):
        problems.append("status must be ok|partial|failed, got %r" % (status,))
    elif status == "failed":
        warnings.append("status is failed: result reported as failed")
    out["checks"]["status"] = status
    # honesty fields
    for field in ("sources", "uncertainty", "changes"):
        if field not in res:
            problems.append("honesty field missing: %s" % field)
        elif res[field] in (None, "", [], {}):
            warnings.append("honesty field empty: %s" % field)
    # placeholders
    ph = walk_placeholders(res)
    if ph:
        problems.append("placeholder strings found: %s" % ", ".join(ph[:10]))
    out["checks"]["placeholders"] = ph
    # referenced files
    missing_files = []
    for key, p in check_paths(res):
        if not isinstance(p, str):
            continue
        cand = p if os.path.isabs(p) else os.path.join(output_dir or ".", p)
        if not os.path.exists(cand) and not os.path.exists(p):
            missing_files.append({"key": key, "path": p})
        elif os.path.isfile(cand) and os.path.getsize(cand) == 0:
            warnings.append("referenced file is empty: %s" % p)
    if missing_files:
        problems.append("referenced files missing: %s" % json.dumps(missing_files, ensure_ascii=False)[:400])
    out["checks"]["missing_files"] = missing_files
    out["ok"] = not problems
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--output-dir", default=None,
                    help="base dir for relative paths (default: dirname of --result)")
    ap.add_argument("--strict", action="store_true", help="exit 2 when problems are found")
    ap.add_argument("--out", default=None, help="optional path to write verify_report.json")
    args = ap.parse_args()
    out_dir = args.output_dir or os.path.dirname(os.path.abspath(args.result))
    rep = verify(args.result, args.case, out_dir)
    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as fh:
                json.dump(rep, fh, ensure_ascii=False, indent=2)
        except Exception as exc:
            print("WARNING: cannot write report: %s" % exc)
    print(json.dumps({"ok": rep["ok"], "problems": rep["problems"],
                      "warnings": rep["warnings"]}, ensure_ascii=False))
    if args.strict and not rep["ok"]:
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # never traceback-crash the verifier
        print(json.dumps({"ok": False, "problems": ["verifier crashed: %s" % exc]}, ensure_ascii=False))
        sys.exit(0)
