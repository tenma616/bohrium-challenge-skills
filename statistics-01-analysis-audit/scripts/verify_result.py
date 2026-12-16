#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_result.py — local contract check for result.json BEFORE finishing.

Checks (read-only):
 1. case.json and result.json are strict JSON (NaN/Infinity rejected);
 2. result.json is a JSON object;
 3. case_id present and equal to the case's case_id (when the case has one);
 4. every output_contract field is present as a TOP-LEVEL key of result.json;
    contract field names are discovered dynamically from the case (dict/list/str
    shapes under any 'output_contract' key) — nothing about hidden cases is assumed;
 5. if the result contains file paths (artifacts/figures/sources/...), those files
    are reported as existing or missing;
 6. optional: checks that 'honest keys' (status/uncertainty/sources/change_records)
    are present and reports warnings without failing.

Usage:
    python verify_result.py --case /input/case.json --result /app/output/result.json
    python verify_result.py --case ... --result ... --output-dir /app/output --json

Prints VERDICT: PASS / FAIL / PASS_WITH_WARNINGS. Exit code 0 when it ran
(including FAIL) and 2 only on usage error, so a FAIL never masks a partial
result. Use --strict-exit to get exit 1 on FAIL.
"""
from __future__ import annotations
import argparse
import json
import os
import re
import sys

try:
    from inspect_case import contract_fields
except Exception:  # noqa: BLE001
    contract_fields = None

BAD_CONST = ("NaN", "Infinity", "-Infinity")


def strict_json(path):
    with open(path, "r", encoding="utf-8-sig") as fh:
        txt = fh.read()
    return json.loads(txt, parse_constant=lambda c: (_ for _ in ()).throw(ValueError("non-finite JSON constant: %s" % c)))


def _fallback_contract_fields(case):
    out = {"fields": [], "blocks": []}

    def walk(obj, depth=0):
        if depth > 12:
            return
        if isinstance(obj, dict):
            for k, v in obj.items():
                if "output_contract" in str(k).lower() or str(k).lower() in ("outputcontract", "contract"):
                    if isinstance(v, dict):
                        for n in v:
                            if n.lower() not in ("type", "description", "version", "notes", "note", "format", "title"):
                                out["fields"].append(n)
                    elif isinstance(v, list):
                        for it in v:
                            if isinstance(it, str) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", it):
                                out["fields"].append(it)
                            elif isinstance(it, dict):
                                for key in ("name", "field", "key", "id"):
                                    if isinstance(it.get(key), str):
                                        out["fields"].append(it[key])
                                        break
                walk(v, depth + 1)
        elif isinstance(obj, list):
            for v in obj:
                walk(v, depth + 1)

    walk(case)
    seen, res = set(), []
    for f in ["case_id"] + out["fields"]:
        if f not in seen:
            seen.add(f)
            res.append(f)
    return {"fields": res, "blocks": []}


def collect_paths(obj, prefix=""):
    """Find string values that look like relative/absolute artifact paths."""
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = "%s.%s" % (prefix, k) if prefix else k
            kl = str(k).lower()
            if isinstance(v, str) and ("/" in v or "\\" in v or
                                       re.search(r"\.(png|svg|pdf|json|csv|tex|md|txt|py|html)$", v.lower())):
                if not v.startswith("http") and len(v) < 300:
                    found.append((p, v))
            elif isinstance(v, (dict, list)):
                found += collect_paths(v, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:200]):
            if isinstance(v, str) and ("/" in v or "\\" in v or
                                       re.search(r"\.(png|svg|pdf|json|csv|tex|md|txt|py|html)$", v.lower())):
                if not v.startswith("http") and len(v) < 300:
                    found.append((prefix, v))
            elif isinstance(v, (dict, list)):
                found += collect_paths(v, prefix)
    return found


def verify(case_path, result_path, output_dir=None, case_obj=None, result_obj=None):
    report = {"case_path": case_path, "result_path": result_path, "errors": [], "warnings": []}
    if case_obj is None:
        try:
            case_obj = strict_json(case_path)
        except Exception as e:  # noqa: BLE001
            report["errors"].append("case.json unreadable: %s: %s" % (type(e).__name__, e))
            case_obj = None
    if result_obj is None:
        try:
            result_obj = strict_json(result_path)
        except Exception as e:  # noqa: BLE001
            report["errors"].append("result.json unreadable or not strict JSON: %s: %s" % (type(e).__name__, e))
            result_obj = None
    if not isinstance(result_obj, dict):
        report["errors"].append("result.json top level is not a JSON object")
        report["verdict"] = "FAIL"
        return report
    cf = contract_fields(case_obj) if (case_obj is not None and contract_fields) else (
        _fallback_contract_fields(case_obj) if case_obj is not None else {"fields": ["case_id"]})
    fields = cf.get("fields", [])
    report["contract_fields"] = fields
    report["missing_contract_fields"] = [f for f in fields if f not in result_obj]
    if report["missing_contract_fields"]:
        report["errors"].append("missing top-level contract fields: %s" % report["missing_contract_fields"])
    # case_id consistency
    expected_id = None
    if isinstance(case_obj, dict):
        expected_id = case_obj.get("case_id") or case_obj.get("id")
    rid = result_obj.get("case_id")
    report["expected_case_id"] = expected_id
    report["result_case_id"] = rid
    if rid in (None, ""):
        report["errors"].append("result.json missing case_id")
    elif expected_id is not None and str(rid) != str(expected_id):
        report["errors"].append("case_id mismatch: result=%r vs case=%r" % (rid, expected_id))
    # paths existence
    paths = collect_paths(result_obj)
    existing, missing = [], []
    base = output_dir or os.path.dirname(os.path.abspath(result_path))
    for p, v in paths:
        cand = [v, os.path.join(base, v), os.path.join(base, os.path.basename(v))]
        # also handle /app/output prefixed paths when running locally
        if v.startswith("/app/output/"):
            cand.append(os.path.join(base, v[len("/app/output/"):]))
        if v.startswith("/skills/"):
            continue
        if any(os.path.exists(c) for c in cand):
            existing.append({"where": p, "value": v})
        else:
            missing.append({"where": p, "value": v})
    report["paths_existing"] = existing[:100]
    report["paths_missing"] = missing[:100]
    if missing:
        report["warnings"].append("result references paths not found locally (may be expected): %s" % [m["value"] for m in missing[:10]])
    # honesty keys
    honest_missing = [k for k in ("status", "uncertainty", "sources", "change_records") if k not in result_obj]
    if honest_missing:
        report["warnings"].append("recommended honesty keys absent from top level: %s" % honest_missing)
    st = str(result_obj.get("status", "")).lower()
    report["status"] = st or None
    report["verdict"] = "FAIL" if report["errors"] else ("PASS_WITH_WARNINGS" if report["warnings"] else "PASS")
    return report


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--output-dir", default=None)
    ap.add_argument("--json", action="store_true", help="only print JSON report")
    ap.add_argument("--strict-exit", action="store_true", help="exit 1 on FAIL (default: always 0)")
    args = ap.parse_args(argv)
    rep = verify(args.case, args.result, args.output_dir)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print("missing_contract_fields:", rep.get("missing_contract_fields", []))
        for e in rep.get("errors", []):
            print("ERROR:", e)
        for w in rep.get("warnings", []):
            print("WARN:", w)
        print("VERDICT:", rep.get("verdict"))
    if args.strict_exit and rep.get("verdict") == "FAIL":
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
