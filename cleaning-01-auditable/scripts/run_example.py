#!/usr/bin/env python3
"""run_example.py -- end-to-end EXAMPLE run on examples/example_case.json.

The input is a synthetic toy case (NOT an official test case). This script is
the executable reference showing how dataclean.py helpers are wired together:

    snapshot -> clean with rule + change log -> quality report from final rows
    -> result.json with contract fields -> deterministic self-check.

Usage:
  python3 run_example.py [--case ../examples/example_case.json]
                         [--out ../examples/demo_output]
"""
import argparse
import json
import os
import sys
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from dataclean import (D, ChangeLog, clean_text, convert_unit, fmt_decimal,  # noqa: E402
                       load_json_exact, parse_number, parse_unit, quality_stats,
                       sha256_file, write_json, _to_jsonable)


def hash_file(path):
    return sha256_file(path)


def naive_baseline(rows):
    """A deliberately naive pipeline used ONLY for the EXAMPLE comparison:
    strips whitespace, drops only exact duplicate rows, replaces empty cells
    with the column mean, never repairs encoding/units, never checks QC bounds.
    """
    seen = set()
    out = []
    for r in rows:
        key = json.dumps(r, sort_keys=True, ensure_ascii=False, default=str)
        if key in seen:
            continue
        seen.add(key)
        out.append({k: (v.strip() if isinstance(v, str) else v) for k, v in r.items()})
    # mean imputation on numeric-looking 'value' column (only empty strings)
    nums = []
    for r in out:
        try:
            nums.append(float(r.get("value", "")))
        except Exception:
            pass
    mean = sum(nums) / len(nums) if nums else None
    for r in out:
        if r.get("value", "") == "" and mean is not None:
            r["value"] = str(mean)
    return out


def main():
    here = os.path.dirname(HERE)
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default=os.path.join(here, "examples", "example_case.json"))
    ap.add_argument("--out", default=os.path.join(here, "examples", "demo_output"))
    args = ap.parse_args()
    case = load_json_exact(args.case)
    os.makedirs(args.out, exist_ok=True)
    rows = case["tables"]["toy_aggregate_table"]["rows"]
    rules = case["rules"]["metric"]
    missing_tokens = rules["missing_tokens"]
    canonical_unit = rules["canonical_unit"]
    key_cols = case["rules"]["key_columns"]
    spec_cols = case["tables"]["toy_aggregate_table"]["columns"]
    out_cols = spec_cols + ["qc_flags"]
    log = ChangeLog()
    cleaned = []
    seen_keys = {}
    dropped = 0
    n_dup_groups = 0
    for i, raw_row in enumerate(rows):
        row = {}
        # --- text fields: encoding repair + trim, every change logged
        for c in spec_cols:
            raw = raw_row.get(c)
            if c == "value" or c == "unit":
                continue  # handled below with type semantics
            val, ops = clean_text(raw)
            row[c] = val
            if ops:
                log.add("toy_aggregate_table", i, c, raw, val, "+".join(ops),
                        "WO-2/enc", "encoding or whitespace fault repaired")
        # --- unit: encoding repair first, then conversion to canonical
        raw_unit = raw_row.get("unit")
        unit_fixed, uops = clean_text(raw_unit)
        if uops:
            log.add("toy_aggregate_table", i, "unit", raw_unit, unit_fixed,
                    "+".join(uops), "WO-3/enc", "unit mojibake repaired")
        # --- value: missing codes first (revision2 rule: never impute)
        raw_val = raw_row.get("value")
        rv_str = raw_val if isinstance(raw_val, str) else ("" if raw_val is None else str(raw_val))
        if rv_str.strip() in set(missing_tokens) or rv_str.strip() == "":
            row["value"] = None
            row["unit"] = canonical_unit
            log.add("toy_aggregate_table", i, "value", raw_val, None,
                    "mark_missing", "WO-4/missing",
                    "token in missing_tokens list; left null, not imputed")
        else:
            parsed = parse_number(raw_val)
            if parsed["value"] is None:
                row["value"] = None
                row["unit"] = canonical_unit
                log.add("toy_aggregate_table", i, "value", raw_val, None,
                        "mark_invalid", "WO-4/invalid", parsed["note"] or "unparseable")
            else:
                dec = parsed["value"]
                if unit_fixed != canonical_unit:
                    newv, factor, ok, reason = convert_unit(dec, unit_fixed, canonical_unit)
                    if ok:
                        log.add("toy_aggregate_table", i, "value", raw_val,
                                fmt_decimal(newv), "unit_convert", "WO-3/unit",
                                f"{fmt_decimal(dec)} {unit_fixed} x {fmt_decimal(factor)} = {fmt_decimal(newv)} {canonical_unit}")
                        dec = newv
                    else:
                        log.add("toy_aggregate_table", i, "unit", unit_fixed, None,
                                "unit_unresolved", "WO-3/unit", reason)
                        row["value"] = None
                        row["unit"] = None
                        log.add("toy_aggregate_table", i, "value", raw_val, None,
                                "mark_invalid", "WO-3/unit", "unit not convertible; left null")
                        dec = None
                if dec is not None:
                    row["value"] = fmt_decimal(dec)  # numeric string; _to_jsonable -> number in JSON
                    row["unit"] = canonical_unit
                    log.add("toy_aggregate_table", i, "value", raw_val, fmt_decimal(dec),
                            "normalize_number", "WO-3/format", "numeric normalization (no rounding)")
        # flags
        row["qc_flags"] = []
        if row["value"] is not None:
            d = D(row["value"])
            if d < D(rules["min"]):
                row["qc_flags"].append("below_qc_min")
            if d > D(rules["max"]):
                row["qc_flags"].append("above_qc_max")
        # key (sample_id already cleaned)
        key = tuple(row.get(k) for k in key_cols)
        if key in seen_keys:
            dropped += 1
            log.add("toy_aggregate_table", i, "row", raw_row, None, "drop_duplicate",
                    "WO-6/dup", f"duplicate group key={key}; kept first occurrence at row {seen_keys[key]}")
            continue
        seen_keys[key] = i
        cleaned.append({c: row.get(c) for c in out_cols})
    # numeric conversion for JSON output + quality stats from the FINAL rows
    final_rows = []
    for r in cleaned:
        r2 = dict(r)
        if r2.get("value") is not None:
            r2["value"] = float(D(r2["value"])) if D(r2["value"]) != D(r2["value"]).to_integral_value() else int(D(r2["value"]))
        final_rows.append(r2)
    q_rules = {
        "columns": {
            "sample_id": {"type": "string"},
            "value": {"type": "number", "min": rules["min"], "max": rules["max"]},
            "unit": {"type": "string"},
            "note": {"type": "string"},
        },
        "key_columns": key_cols,
    }
    quality = quality_stats(final_rows, q_rules)

    # naive baseline for honest local comparison
    base = naive_baseline(rows)
    base_nums = []
    for r in base:
        try:
            base_nums.append(float(r.get("value")))
        except Exception:
            pass
    base_units = {}
    for r in base:
        base_units[r.get("unit")] = base_units.get(r.get("unit"), 0) + 1
    base_report = {
        "n_rows": len(base),
        "n_rows_original": len(rows),
        "exact_duplicates_dropped": len(rows) - len(base),
        "distinct_unit_strings": base_units,
        "missing_cells_still_literal_tokens": sum(
            1 for r in base if str(r.get("value", "")).strip() in ("ND", "-999", "")),
        "n_values_in_original_units": len(base_nums),
        "note": "EXAMPLE-ONLY naive baseline: no mojibake repair, no unit conversion, exact-row dedup, mean-impute empty values.",
    }
    skill_summary = {
        "n_rows_original": len(rows),
        "n_rows_final": len(final_rows),
        "duplicate_rows_dropped": dropped,
        "n_changes_logged": len(log.entries),
        "missing_values_null": quality["columns"]["value"]["n_missing"],
        "values_above_qc_max": quality["columns"]["value"]["n_above_max"],
        "all_units_canonical": all(r.get("unit") == canonical_unit for r in final_rows),
        "note": "EXAMPLE-ONLY skill-guided run using rules in example_case.json.",
    }

    # write artifacts
    tables_dir = os.path.join(args.out, "tables")
    qual_dir = os.path.join(args.out, "quality")
    os.makedirs(tables_dir, exist_ok=True)
    os.makedirs(qual_dir, exist_ok=True)
    write_json(os.path.join(tables_dir, "toy_aggregate_table.json"), final_rows)
    write_json(os.path.join(qual_dir, "quality_report.json"), quality)
    change_dict = log.to_dict(case_id=case.get("case_id"))
    write_json(os.path.join(args.out, "change_record.json"), change_dict)
    write_json(os.path.join(args.out, "comparison_baseline_vs_skill.json"),
               {"baseline_naive": base_report, "skill_guided": skill_summary})
    result = {
        "case_id": case["case_id"],
        "_notice": "EXAMPLE ONLY — generated by run_example.py on the synthetic toy case; not an official case result.",
        "cleaned_table": final_rows,
        "quality_report": quality,
        "change_record": change_dict["changes"],
        "uncertainty": [
            "EXAMPLE ONLY synthetic case; not suitable as a benchmark result.",
            "Row S1 duplicated: kept first occurrence by the rule 'keep first in raw order'.",
            "ND / -999 / empty were treated as missing per rules.metric.missing_tokens; no imputation.",
        ],
        "status": "example",
        "sources": {"input": os.path.basename(args.case), "input_sha256": hash_file(args.case)},
        "evidence": {
            "cleaned_table": "tables/toy_aggregate_table.json",
            "quality_report": "quality/quality_report.json",
            "change_record": "change_record.json",
        },
    }
    write_json(os.path.join(args.out, "result.json"), result)
    print(json.dumps({"out": args.out, "final_rows": len(final_rows),
                      "changes": len(log.entries),
                      "missing": quality["columns"]["value"]["n_missing"],
                      "above_max": quality["columns"]["value"]["n_above_max"]},
                     ensure_ascii=False))

    # self-check: recompute from the persisted table file, compare to quality_report
    persisted = json.load(open(os.path.join(tables_dir, "toy_aggregate_table.json"), encoding="utf-8"))
    recomp = quality_stats(persisted, q_rules)
    assert recomp == quality, "quality report does not match persisted table"
    print("SELF-CHECK OK: quality report == recomputation from written table")
    return 0


if __name__ == "__main__":
    sys.exit(main())
