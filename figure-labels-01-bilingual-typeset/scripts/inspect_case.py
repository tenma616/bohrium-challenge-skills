#!/usr/bin/env python3
"""inspect_case.py — dump the structure of case.json so the agent reads real fields.

Usage:
  python3 inspect_case.py --case /input/case.json --out /app/work [--max-str 400]

Writes <out>/case_map.json with:
  - case_id (if found), top-level keys, output_contract field names
  - a recursive path map (depth-limited) with types and short string previews
  - candidate label/text objects (dicts that look like label entries)
  - candidate language keys and font keys (heuristic; always re-read the case yourself)
Never modifies the input. Exit 0 even on malformed JSON (writes an error map).
"""
import argparse
import json
import os
import re
import sys


def is_labelish(d):
    if not isinstance(d, dict):
        return False
    keys = {str(k).lower() for k in d.keys()}
    text_keys = {"text", "original_text", "label", "label_text", "replacement",
                 "replacement_text", "correct_text", "new_text", "target_text",
                 "source_text", "translation", "english", "chinese", "zh", "en"}
    pos_keys = {"position", "bbox", "box", "rect", "coordinates", "coords",
                "location", "region", "object", "object_id", "target_object", "x", "y"}
    return bool(keys & text_keys) and bool(keys & pos_keys)


def walk(obj, path="$", depth=0, max_depth=8, max_str=400, out=None):
    if out is None:
        out = []
    if depth > max_depth:
        out.append({"path": path, "type": type(obj).__name__, "note": "depth cutoff"})
        return out
    if isinstance(obj, dict):
        out.append({"path": path, "type": "dict", "keys": [str(k) for k in obj.keys()]})
        for k, v in obj.items():
            walk(v, f"{path}.{k}", depth + 1, max_depth, max_str, out)
    elif isinstance(obj, list):
        out.append({"path": path, "type": "list", "length": len(obj)})
        for i, v in enumerate(obj[:60]):
            walk(v, f"{path}[{i}]", depth + 1, max_depth, max_str, out)
        if len(obj) > 60:
            out.append({"path": path, "type": "note", "note": f"list truncated, length={len(obj)}"})
    else:
        s = obj if isinstance(obj, str) else repr(obj)
        out.append({"path": path, "type": type(obj).__name__,
                    "preview": s[:max_str] + ("..." if len(s) > max_str else "")})
    return out


def find_labels(obj, out=None, path="$"):
    if out is None:
        out = []
    if isinstance(obj, dict):
        if is_labelish(obj):
            out.append({"path": path, "entry": obj})
        for k, v in obj.items():
            find_labels(v, out, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            find_labels(v, out, f"{path}[{i}]")
    return out


def find_key_hits(obj, patterns, out=None, path="$"):
    if out is None:
        out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if any(re.search(p, str(k), re.I) for p in patterns):
                out.append({"path": f"{path}.{k}", "key": str(k),
                            "value_preview": repr(v)[:300]})
            find_key_hits(v, patterns, out, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            find_key_hits(v, patterns, out, f"{path}[{i}]")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", default="/app/work")
    ap.add_argument("--max-str", type=int, default=400)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    result = {"case_path": a.case, "error": None}
    try:
        with open(a.case, "r", encoding="utf-8-sig") as f:
            case = json.load(f)
    except Exception as e:
        result["error"] = f"{type(e).__name__}: {e}"
        case = None
    if case is not None:
        result["case_id"] = case.get("case_id") if isinstance(case, dict) else None
        result["top_level_keys"] = list(case.keys()) if isinstance(case, dict) else None
        oc = None
        if isinstance(case, dict):
            for k in ("output_contract", "outputContract", "contract"):
                if isinstance(case.get(k), dict):
                    oc = case[k]
                    break
        result["output_contract_field_names"] = list(oc.keys()) if isinstance(oc, dict) else None
        result["output_contract_preview"] = oc
        result["structure"] = walk(case, "$", max_str=a.max_str)
        labels = find_labels(case)
        result["candidate_label_entries"] = labels[:200]
        result["candidate_label_count"] = len(labels)
        result["language_key_hits"] = find_key_hits(
            case, [r"lang", r"version", r"bilingual", r"translat", r"英文", r"中文", r"locale"])
        result["font_key_hits"] = find_key_hits(
            case, [r"font", r"family", r"size", r"weight", r"字号", r"字体"])
        result["requested_language_hits"] = find_key_hits(
            case, [r"output.*lang", r"target.*lang", r"languages", r"required.*version",
                   r"language.*version"])
    out_path = os.path.join(a.out, "case_map.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"wrote {out_path}")
    print(json.dumps({
        "case_id": result.get("case_id"),
        "top_level_keys": result.get("top_level_keys"),
        "output_contract_field_names": result.get("output_contract_field_names"),
        "candidate_label_count": result.get("candidate_label_count"),
        "language_key_hits": [h["path"] for h in result.get("language_key_hits", [])][:20],
        "font_key_hits": [h["path"] for h in result.get("font_key_hits", [])][:20],
        "error": result["error"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
