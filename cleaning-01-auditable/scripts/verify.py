#!/usr/bin/env python3
"""verify.py -- structural and evidence self-check for /app/output/result.json.

Checks:
  1. result.json exists and is strict JSON (no NaN/Infinity).
  2. case_id present and consistent with case.json.
  3. every output_contract field exists at the TOP LEVEL of result.json
     (unless the contract explicitly nests it) and is not empty.
  4. every JSON artifact under the output directory parses strictly.
  5. hashes in evidence/input_manifest.json match the raw files.
  6. hashes in result["evidence_manifest"] (if present) match artifacts.

The contract is read from case.json: any key containing 'output_contract' /
'outputContract' / 'result_contract'; its value may be a dict (keys required;
'required' / 'fields' lists honoured) or a list of field names.

Exit code: always 0 unless --strict is given (so a harness never mistakes a
failed check for a crashed tool); the printed VERDICT is authoritative.

Usage:
  python3 verify.py --case /input/case.json --result /app/output/result.json \
      --output-dir /app/output
"""
import argparse
import json
import os
import sys


def load_strict(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def find_contracts(obj, path=""):
    hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else str(k)
            kl = str(k).lower().replace(" ", "_")
            if ("output_contract" in kl or "outputcontract" in kl
                    or "result_contract" in kl or kl in ("outputs", "required_outputs")):
                if isinstance(v, (dict, list)):
                    hits.append((p, v))
            if isinstance(v, (dict, list)):
                hits.extend(find_contracts(v, p))
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:100]):
            if isinstance(v, (dict, list)):
                hits.extend(find_contracts(v, f"{path}[{i}]"))
    return hits


def extract_required(contract):
    """Return ordered required top-level field names from a contract value."""
    META = {"description", "desc", "notes", "note", "how_to", "rationale",
            "version", "schema_version", "format", "schema"}
    if isinstance(contract, list):
        out = []
        for item in contract:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                for k in ("field", "name", "key"):
                    if isinstance(item.get(k), str):
                        out.append(item[k])
                        break
        return out
    if isinstance(contract, dict):
        for key in ("required", "required_fields", "top_level_fields"):
            v = contract.get(key)
            if isinstance(v, list):
                return [x if isinstance(x, str) else (x.get("name") or x.get("field") or x.get("key"))
                        for x in v if isinstance(x, (str, dict))]
        for key in ("fields", "properties"):
            v = contract.get(key)
            if isinstance(v, list):
                return [x if isinstance(x, str) else (x.get("name") or x.get("field") or x.get("key"))
                        for x in v if isinstance(x, (str, dict))]
            if isinstance(v, dict):
                return list(v.keys())
        named = [k for k in contract.keys() if str(k).lower() not in META]
        if named:
            return named
        if contract and all(str(k).lower() in META for k in contract):
            return []
        return list(contract.keys())
    return []


def find_case_id(case, result):
    for k in ("case_id", "caseId", "id"):
        if isinstance(case, dict) and isinstance(case.get(k), str):
            return case[k], k
    # look for case_id nested
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("case_id", "caseId") and isinstance(v, str):
                    return v
                r = walk(v)
                if r:
                    return r
        elif isinstance(o, list):
            for v in o[:20]:
                r = walk(v)
                if r:
                    return r
        return None
    return walk(case), "nested"


def strict_scan_json(root, skip_dirs=("raw",)):
    bad = []
    good = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs]
        for fn in filenames:
            if not fn.lower().endswith(".json"):
                continue
            p = os.path.join(dirpath, fn)
            try:
                with open(p, "r", encoding="utf-8-sig") as f:
                    json.loads(f.read(), parse_constant=lambda x: (_ for _ in ()).throw(ValueError("non-finite " + x)))
                good += 1
            except Exception as e:
                bad.append({"path": p, "error": str(e)[:300]})
    return good, bad


def sha256_file(path):
    import hashlib
    h = hashlib.md5() if False else hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--output-dir", default="/app/output")
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    report = {"checks": {}, "errors": [], "warnings": []}
    errors, warnings = report["errors"], report["warnings"]

    # 1. result.json strict
    try:
        result = load_strict(args.result)
        if not isinstance(result, dict):
            errors.append("result.json top level must be a JSON object")
            result = {}
        report["checks"]["result_json_parses"] = True
    except Exception as e:
        errors.append(f"result.json missing or invalid JSON: {e}")
        result = {}
        report["checks"]["result_json_parses"] = False

    # 2. case_id
    case = {}
    try:
        case = load_strict(args.case)
    except Exception as e:
        warnings.append(f"cannot load case.json for contract check: {e}")
    expected_id, id_key = find_case_id(case, result)
    got_id = result.get("case_id", result.get("caseId"))
    if expected_id and got_id != expected_id:
        errors.append(f"case_id mismatch: result={got_id!r} expected={expected_id!r} (case key {id_key})")
    elif expected_id and got_id == expected_id:
        report["checks"]["case_id_matches"] = True
    elif not got_id:
        errors.append("result.json is missing case_id")

    # 3. output_contract fields
    contracts = find_contracts(case) if isinstance(case, (dict, list)) else []
    required = []
    contract_paths = []
    for p, c in contracts:
        contract_paths.append(p)
        for f in extract_required(c):
            if f and f not in required:
                required.append(f)
    report["contract_paths"] = contract_paths
    report["required_top_level_fields"] = required
    missing, empty = [], []
    for f in required:
        if f in result:
            v = result[f]
            if v is None or v == "" or v == [] or v == {}:
                empty.append(f)
        else:
            # tolerate dotted path defined by contract
            if "." in f:
                cur = result
                ok = True
                for part in f.split("."):
                    if isinstance(cur, dict) and part in cur:
                        cur = cur[part]
                    else:
                        ok = False
                        break
                if not ok:
                    missing.append(f)
            else:
                missing.append(f)
    if missing:
        errors.append("missing output_contract fields at result.json top level: " + ", ".join(missing))
    if empty:
        warnings.append("contract fields present but empty: " + ", ".join(empty))
    report["missing_contract_fields"] = missing
    report["empty_contract_fields"] = empty
    if not missing and required:
        report["checks"]["contract_fields_present"] = True

    # 4. JSON scan
    if os.path.isdir(args.output_dir):
        good, bad = strict_scan_json(args.output_dir)
        report["checks"]["json_artifacts_valid"] = len(bad) == 0
        report["n_json_valid"] = good
        for b in bad:
            errors.append(f"invalid JSON artifact {b['path']}: {b['error']}")
    else:
        errors.append(f"output dir not found: {args.output_dir}")

    # 5. input manifest hashes
    manifest_path = os.path.join(args.output_dir, "evidence", "input_manifest.json")
    verified = 0
    if os.path.isfile(manifest_path):
        try:
            man = load_strict(manifest_path)
            for f in man.get("files", []):
                snap = f.get("snapshot") or f.get("path")
                if snap and os.path.isfile(snap) and f.get("sha256"):
                    actual = sha256_file(snap)
                    if actual != f["sha256"]:
                        # try relative to output dir
                        alt = os.path.join(args.output_dir, os.path.relpath(snap, "/app/output"))
                        if os.path.isfile(alt) and sha256_file(alt) == f["sha256"]:
                            actual = f["sha256"]
                    if actual != f["sha256"]:
                        errors.append(f"input snapshot hash mismatch for {snap}")
                    else:
                        verified += 1
                elif f.get("exists", True) and snap and not os.path.isfile(snap):
                    warnings.append(f"snapshot listed in manifest but not found: {snap}")
            report["checks"]["input_manifest_hashes_ok"] = True
        except Exception as e:
            errors.append(f"input_manifest invalid: {e}")
    else:
        warnings.append("no evidence/input_manifest.json found (snapshot evidence missing)")
    report["n_input_hashes_verified"] = verified

    # 6. evidence_manifest in result
    ev = result.get("evidence_manifest") if isinstance(result, dict) else None
    ev_ok = 0
    if isinstance(ev, dict):
        arts = ev.get("artifacts") or ev.get("files") or []
        for a in arts:
            if not isinstance(a, dict):
                continue
            p = a.get("path")
            h = a.get("sha256")
            if not p or not h:
                continue
            cand = p if os.path.isabs(p) else os.path.join(args.output_dir, p)
            if not os.path.isfile(cand):
                # relative to output parent? or to evidence dir
                cand2 = os.path.join(args.output_dir, "evidence", p)
                if os.path.isfile(cand2):
                    cand = cand2
                else:
                    warnings.append(f"evidence artifact missing: {p}")
                    continue
            if sha256_file(cand) != h:
                errors.append(f"evidence artifact hash mismatch: {p}")
            else:
                ev_ok += 1
    report["n_evidence_hashes_verified"] = ev_ok

    # final verdict
    report["verdict"] = "PASS" if not errors else "FAIL"
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if errors:
        print("\nVERDICT: FAIL")
    else:
        print("\nVERDICT: PASS")
    if args.strict and errors:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
