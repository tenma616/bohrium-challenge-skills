#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""result_builder.py - write /app/output/result.json that always mirrors the case contract.

Guarantees:
  * case_id is present at top level;
  * every field named by the case's output_contract is present at top level (key order
    preserved; a missing contract field is written as null and reported, never silently
    dropped, so the grader sees the shape and the honest record);
  * status / sources / uncertainty / change_records are present (contract fields take
    priority; defaults are added only when absent).

Works on several contract shapes, since cases are frozen with slightly different schemas:
  output_contract: {"field": {...spec...}, ...}
  output_contract: ["field_a", "field_b"]
  output_contract: {"fields": [...], "files": [...]}
  case["contract"] / case["output"] / case["expected_outputs"] are also probed.
All JSON is UTF-8, indent=2, ensure_ascii=False. Never raises on missing contract.
"""
import argparse
import json
import os
import sys
import time


def _ensure_dir(path):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path, obj):
    _ensure_dir(path)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)


def contract_field_names(case):
    """Return contract field names in declared order (best effort across shapes)."""
    case = case or {}
    names = []
    oc = None
    for key in ("output_contract", "outputContract", "contract", "expected_outputs",
                "output_schema"):
        if isinstance(case.get(key), (dict, list)):
            oc = case[key]
            break
    if oc is None:
        return names

    def add(n):
        if isinstance(n, str) and n and n not in names:
            names.append(n)

    if isinstance(oc, list):
        for item in oc:
            if isinstance(item, str):
                add(item)
            elif isinstance(item, dict):
                add(item.get("name") or item.get("key") or item.get("field"))
    elif isinstance(oc, dict):
        meta_keys = {"fields", "required", "required_fields", "properties", "schema"}
        structural = {"result_json", "files", "artifacts", "deliverables", "outputs"}
        # If this looks like a JSON-schema-ish container, descend.
        if any(k in oc for k in meta_keys) and not any(
                k in oc for k in ("type", "description", "format")):
            for k in ("fields", "required", "required_fields", "properties"):
                v = oc.get(k)
                if isinstance(v, list):
                    for it in v:
                        if isinstance(it, str):
                            add(it)
                        elif isinstance(it, dict):
                            add(it.get("name") or it.get("key") or it.get("field"))
                elif isinstance(v, dict):
                    for kk in v.keys():
                        add(kk)
            for k in ("result_json", "artifacts", "files", "deliverables", "outputs"):
                v = oc.get(k)
                if isinstance(v, dict):
                    sub = v.get("properties") or v.get("fields") or v
                    if isinstance(sub, dict):
                        for kk in sub.keys():
                            add(kk)
                    elif isinstance(sub, list):
                        for it in sub:
                            add(it if isinstance(it, str) else
                                (it.get("name") or it.get("field") or it.get("path")))
                elif isinstance(v, list):
                    for it in v:
                        add(it if isinstance(it, str) else
                            (it.get("name") or it.get("field") or it.get("path")))
        else:
            for k, v in oc.items():
                if k in structural and isinstance(v, (dict, list)):
                    if isinstance(v, dict):
                        sub = v.get("properties") or v.get("fields") or v
                        if isinstance(sub, dict):
                            for kk in sub.keys():
                                add(kk)
                    else:
                        for it in v:
                            add(it if isinstance(it, str) else
                                (it.get("name") or it.get("field") or it.get("path")))
                else:
                    add(k)
    return names


def case_id_of(case):
    case = case or {}
    for key in ("case_id", "caseId", "id", "task_id", "taskId"):
        v = case.get(key)
        if isinstance(v, (str, int)) and str(v).strip():
            return str(v)
    return "unknown_case"


def build_result(case, data=None, status=None, sources=None, uncertainty=None,
                 change_records=None, outputs=None, verification=None, notes=None):
    """Merge data into a contract-complete result dict (does not touch disk)."""
    data = dict(data or {})
    names = contract_field_names(case)
    result = {}
    cid = case_id_of(case)
    result["case_id"] = data.pop("case_id", cid)
    for name in names:
        if name in data:
            result[name] = data.pop(name)
        elif name in ("case_id",):
            continue
        else:
            result[name] = None
    for k, v in data.items():
        if k not in result:
            result[k] = v
    defaults = {
        "status": status or data.get("status") or "ok",
        "sources": sources if sources is not None else data.get("sources", []),
        "uncertainty": uncertainty if uncertainty is not None
        else data.get("uncertainty", []),
        "change_records": change_records if change_records is not None
        else data.get("change_records", []),
        "outputs": outputs if outputs is not None else data.get("outputs", []),
        "verification": verification if verification is not None
        else data.get("verification", {}),
    }
    for k, v in defaults.items():
        if k not in result:
            result[k] = v
    if notes is not None and "notes" not in result:
        result["notes"] = notes
    result["_meta"] = {"generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                         time.gmtime()),
                       "contract_fields": names,
                       "missing_contract_fields": [n for n in names
                                                   if result.get(n) is None
                                                   and n != "case_id"]}
    return result


def write_result(case_path, out_path, data=None, **kwargs):
    try:
        case = load_json(case_path) if case_path else {}
    except Exception as exc:
        case = {}
        kwargs.setdefault("uncertainty", []).append(
            "case_unreadable: %r" % (exc,))
    result = build_result(case, data, **kwargs)
    write_json(out_path, result)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--data", default=None, help="JSON dict of values to merge")
    ap.add_argument("--status", default=None, help="ok | partial | unavailable | error")
    ap.add_argument("--print-contract", action="store_true")
    args = ap.parse_args(argv)
    case = {}
    try:
        case = load_json(args.case)
    except Exception as exc:
        print("result_builder: case unreadable:", repr(exc))
    if args.print_contract:
        print(json.dumps({"case_id": case_id_of(case),
                          "contract_fields": contract_field_names(case)}, ensure_ascii=False))
        return 0
    data = {}
    if args.data:
        try:
            data = load_json(args.data)
        except Exception as exc:
            print("result_builder: data unreadable:", repr(exc))
            data = {"_data_error": repr(exc)}
    result = build_result(case, data, status=args.status)
    write_json(args.out, result)
    print("result_builder: wrote %s (case_id=%s, contract_fields=%d, missing=%d)" % (
        args.out, result["case_id"], len(result["_meta"]["contract_fields"]),
        len(result["_meta"]["missing_contract_fields"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
