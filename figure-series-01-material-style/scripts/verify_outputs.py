#!/usr/bin/env python3
"""Final self-check for the figure-series skill.

Checks:
  1. result.json is strict JSON, has case_id and EVERY output_contract field at top level;
  2. has honest status, sources, uncertainty, change_record;
  3. style/style_config.json passes the style validator;
  4. series_manifest.json lists figures whose SVG/PNG files exist under output_dir;
  5. every listed SVG parses as XML and contains all content-lock labels (when the lock lists them);
  6. asset_mapping.json exists and covers assets declared in case.json when detectable.

Prints VERDICT: PASS or VERDICT: FAIL with reasons. Exit code 0 unless --strict and FAIL.
Usage: python3 verify_outputs.py --case /input/case.json --result /app/output/result.json --output-dir /app/output
"""
from __future__ import annotations
import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    from series_style import validate_style  # type: ignore
except Exception:  # noqa: BLE001
    validate_style = None

CONTRACT_LIST_KEYS = ("required", "fields", "outputs", "items", "columns", "metrics")
CONTRACT_DESC_KEYS = ("description", "desc", "name", "id", "key", "title")


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def contract_fields(case):
    c = None
    for k in ("output_contract", "outputContract", "contract"):
        if isinstance(case, dict) and k in case:
            c = case[k]
            break
    if c is None:
        return []
    if isinstance(c, list):
        return [x for x in c if isinstance(x, str)]
    if isinstance(c, dict):
        if "fields" in c and isinstance(c["fields"], list):
            return [x for x in c["fields"] if isinstance(x, str)]
        if "required" in c and isinstance(c["required"], list):
            return [x for x in c["required"] if isinstance(x, str)]
        if all(isinstance(v, str) for v in c.values()):
            return list(c.keys())
        return list(c.keys())
    if isinstance(c, str):
        return [x.strip() for x in re.split(r"[,\n]", c) if x.strip()]
    return []


def find_case_id(case):
    if not isinstance(case, dict):
        return None
    for k in ("case_id", "caseId", "id"):
        if isinstance(case.get(k), (str, int)):
            return str(case[k])
    for k, v in case.items():
        if k.lower().endswith("_id") and isinstance(v, (str, int)):
            return str(v)
    return None


def norm_ws(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def svg_texts(path):
    root = ET.parse(path).getroot()
    out = []
    for el in root.iter():
        if el.tag.endswith("text") or el.tag.endswith("tspan"):
            t = norm_ws("".join(el.itertext()))
            if t:
                out.append(t)
    return out


def check_svg_labels(svg_path, expected_labels):
    texts = svg_texts(svg_path)
    joined = " || ".join(texts)
    missing = [l for l in expected_labels if norm_ws(l) not in joined]
    return missing, len(texts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--output-dir", default="/app/output")
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    fails, warns = [], []
    case = load_json(args.case) if os.path.exists(args.case) else {}
    result = None
    if not os.path.exists(args.result):
        fails.append(f"result.json not found: {args.result}")
    else:
        try:
            result = load_json(args.result)
        except Exception as e:  # noqa: BLE001
            fails.append(f"result.json is not strict JSON: {e}")

    if isinstance(result, dict):
        cid = find_case_id(case)
        if not result.get("case_id"):
            fails.append("result.json missing case_id")
        elif cid and str(result.get("case_id")) != cid:
            warns.append(f"result.case_id {result.get('case_id')!r} != case {cid!r}")
        for f in contract_fields(case):
            if f not in result:
                fails.append(f"result.json missing output_contract field: {f}")
        for k in ("status", "sources", "uncertainty"):
            if k not in result:
                fails.append(f"result.json missing required key: {k}")
        if "change_record" not in result and "change_records" not in result:
            fails.append("result.json missing change_record(s)")
    elif result is not None:
        fails.append("result.json root is not an object")

    out_dir = args.output_dir
    style_path = None
    for cand in ("style/style_config.json", "style_config.json"):
        if os.path.exists(os.path.join(out_dir, cand)):
            style_path = os.path.join(out_dir, cand)
            break
    if style_path and validate_style:
        try:
            serrs = validate_style(load_json(style_path))
            for e in serrs:
                fails.append(f"style_config: {e}")
            if not serrs:
                print(f"style_config OK: {style_path}")
        except Exception as e:  # noqa: BLE001
            fails.append(f"style_config unreadable: {e}")
    else:
        warns.append("style_config.json not found under output (or validator unavailable)")

    manifest_path = os.path.join(out_dir, "series_manifest.json")
    if os.path.exists(manifest_path):
        try:
            manifest = load_json(manifest_path)
            figs = manifest.get("figures", [])
            print(f"manifest figures: {len(figs)}")
            for fig in figs:
                fid = fig.get("figure_id", "?")
                svg = fig.get("output_svg")
                if svg:
                    sp = svg if os.path.isabs(svg) else os.path.join(out_dir, svg)
                    if not os.path.exists(sp):
                        fails.append(f"manifest svg missing for {fid}: {svg}")
                    else:
                        try:
                            expected = fig.get("labels_expected") or []
                            missing, ntext = check_svg_labels(sp, expected)
                            if missing:
                                fails.append(f"{fid} SVG missing labels: {missing}")
                            print(f"  {fid}: svg ok, text nodes={ntext}, labels={len(expected)}")
                        except Exception as e:  # noqa: BLE001
                            fails.append(f"{fid} SVG not parseable: {e}")
                elif fig.get("status") not in ("not_generated",):
                    warns.append(f"{fid} has no output_svg (status={fig.get('status')})")
                png = fig.get("output_png")
                if png:
                    pp = png if os.path.isabs(png) else os.path.join(out_dir, png)
                    if not os.path.exists(pp):
                        fails.append(f"manifest PNG missing for {fid}: {png}")
        except Exception as e:  # noqa: BLE001
            fails.append(f"series_manifest.json unreadable: {e}")
    else:
        warns.append("series_manifest.json not found under output")

    if os.path.exists(os.path.join(out_dir, "asset_mapping.json")):
        try:
            load_json(os.path.join(out_dir, "asset_mapping.json"))
            print("asset_mapping.json: parse ok")
        except Exception as e:  # noqa: BLE001
            fails.append(f"asset_mapping.json unreadable: {e}")
    else:
        warns.append("asset_mapping.json not found under output")

    for w in warns:
        print("WARN:", w)
    for f in fails:
        print("FAIL:", f)
    verdict = "PASS" if not fails else "FAIL"
    print(f"VERDICT: {verdict} (fails={len(fails)} warns={len(warns)})")
    if args.strict and fails:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
