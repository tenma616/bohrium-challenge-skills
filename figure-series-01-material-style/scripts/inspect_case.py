#!/usr/bin/env python3
"""Dump the structure of /input/case.json so the agent can plan from REAL keys.

Usage:
    python3 inspect_case.py --case /input/case.json --out /app/work

Writes <out>/case_map.json and prints a compact overview. Stdlib only.
"""
from __future__ import annotations
import argparse
import json
import os
import sys


def summarize(value, depth=0):
    if isinstance(value, dict):
        return {str(k): summarize(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        if depth >= 3:
            return {"__list_len__": len(value)}
        return [summarize(v, depth + 1) for v in value[:8]] + (
            [{"__truncated__": True, "__total__": len(value)}] if len(value) > 8 else []
        )
    if isinstance(value, str):
        if len(value) <= 300:
            return value
        return value[:300] + f"... [total {len(value)} chars]"
    return value


def walk_paths(obj, prefix=""):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{prefix}.{k}" if prefix else k
            out.append((p, type(v).__name__, len(v) if isinstance(v, (list, dict, str)) else None))
            if isinstance(v, dict):
                out.extend(walk_paths(v, p))
            elif isinstance(v, list) and v and isinstance(v[0], dict):
                out.extend(walk_paths(v[0], p + "[0]"))
    return out


def guess_keys(top):
    guesses = {}
    for k, v in top.items():
        lk = k.lower()
        if "case_id" in lk or lk in ("id",) or (lk.endswith("_id") and "case" in lk):
            guesses.setdefault("case_id_candidates", []).append(k)
        if "output_contract" in lk or "contract" in lk:
            guesses["output_contract"] = k
        if any(t in lk for t in ("figure", "fig", "image", "asset", "material", "style",
                                 "reference", "palette", "output", "task", "language")):
            guesses.setdefault("related_keys", []).append(k)
        if "figure" in lk or "asset" in lk or "material" in lk:
            if isinstance(v, list):
                guesses.setdefault("list_keys", []).append(k)
    return guesses


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--out", default="/app/work")
    args = ap.parse_args()
    if not os.path.exists(args.case):
        print(f"CASE NOT FOUND: {args.case}")
        return 2
    try:
        with open(args.case, "r", encoding="utf-8") as f:
            raw = f.read()
        data = json.loads(raw)
    except Exception as e:
        print(f"CASE UNREADABLE: {e}")
        return 2
    os.makedirs(args.out, exist_ok=True)
    top = data if isinstance(data, dict) else {"__root_list__": data}
    out_map = {
        "case_path": os.path.abspath(args.case),
        "bytes": len(raw.encode("utf-8")),
        "top_level_keys": list(top.keys()),
        "guesses": guess_keys(top),
        "paths": [{"path": p, "type": t, "size": s} for p, t, s in walk_paths(top)],
        "structure": summarize(top),
    }
    out_path = os.path.join(args.out, "case_map.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out_map, f, ensure_ascii=False, indent=2)
    print(f"case: {args.case} ({out_map['bytes']} bytes)")
    print("top-level keys:", ", ".join(out_map["top_level_keys"]))
    for k, v in out_map["guesses"].items():
        print(f"{k}: {v}")
    print(f"case_map written: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
