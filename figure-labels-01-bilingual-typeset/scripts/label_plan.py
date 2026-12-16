#!/usr/bin/env python3
"""label_plan.py — extract label candidates from case.json, validate a label_plan.json
authored by the agent, and cross-check bilingual (zh/en) pairs.

Subcommands:
  extract   --case /input/case.json [--out /app/work]
      Writes <out>/label_candidates.json: label-like dicts and plain string hits
      found under keys mentioning label/text/caption/annotation. Heuristic only —
      the agent must still author label_plan.json by reading the real case.
  validate  --plan /app/work/label_plan.json [--out /app/work/plan_validation.json]
      Checks required fields, languages, replacement texts, and preservation:
      digits / units / symbols in original_text should appear in replacement
      (warning when they vanish), qualifiers flagged, needs_confirmation counted.
      Prints a summary; exit code 0 (findings are data; read them).
  bilingual --plan /app/work/label_plan.json
      For labels with a `bilingual` dict having >=2 languages: checks each language
      has non-empty text, numbers/symbols parity across languages (warns on loss),
      and reports labels where a requested language is missing.

All results are written as JSON; no third-party dependencies.
"""
import argparse
import json
import os
import re
import sys

SYMBOLS = ["±", "×", "µ", "μ", "°", "²", "³", "⁻", "⁺", "→", "←", "≥", "≤", "≈", "~",
           "α", "β", "γ", "δ", "θ", "λ", "σ", "Δ", "Ω", "%"]
UNITS_RE = re.compile(
    r"(?<![A-Za-z])(mg|kg|µg|ug|ng|mL|µL|uL|L|mM|µM|uM|nM|pM|M|mMolar|µmol|umol|mol|"
    r"m|cm|mm|µm|um|nm|s|ms|min|h|hr|day|days|°C|K|Pa|kPa|MPa|Hz|kHz|MHz|V|mV|A|mA|"
    r"W|kW|J|kJ|cal|kcal|Da|kDa|rpm|g|mg/dL|ng/mL|IU)(?![A-Za-z])")

QUALIFIERS = ["significantly", "significant", "in vitro", "in vivo", "ex vivo",
              "vs.", "versus", "control", "n =", "n=", "mean", "±", "p <", "p<",
              "approximately", "about", "simulated", "experimental", "predicted",
              "显著", "体外", "体内", "对照", "均值", "近似"]


def load(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def extract(case_path, out_dir):
    case = load(case_path)
    candidates = {"label_like_entries": [], "string_hits": [], "paths_seen": []}
    key_re = re.compile(r"(label|text|caption|annotation|term|glossary|translation|"
                        r"替换|标签|文字|译)", re.I)
    seen = set()

    def visit(obj, path="$"):
        if isinstance(obj, dict):
            if any(key_re.search(str(k)) for k in obj.keys()):
                for k in obj.keys():
                    if key_re.search(str(k)) and not isinstance(obj[k], (dict, list)):
                        s = str(obj[k])
                        if s.strip() and s not in seen:
                            seen.add(s)
                            candidates["string_hits"].append(
                                {"path": f"{path}.{k}", "text": s[:300]})
                if ("text" in obj or "original" in obj or "original_text" in obj or
                        "label" in obj or "label_id" in obj) and \
                        len(obj) <= 20:
                    candidates["label_like_entries"].append({"path": path, "entry": obj})
            for k, v in obj.items():
                visit(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                visit(v, f"{path}[{i}]")
        elif isinstance(obj, str) and len(obj) <= 300:
            if path.rsplit(".", 1)[-1].lower() in ("text", "label", "caption") and obj not in seen:
                seen.add(obj)
                candidates["string_hits"].append({"path": path, "text": obj})

    visit(case)
    os.makedirs(out_dir, exist_ok=True)
    p = os.path.join(out_dir, "label_candidates.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(candidates, f, ensure_ascii=False, indent=2)
    print(f"wrote {p}: {len(candidates['label_like_entries'])} label-like entries, "
          f"{len(candidates['string_hits'])} string hits")
    return 0


def symbols_in(text):
    return sorted({s for s in SYMBOLS if s in text})


def digits_in(text):
    return sorted(set(re.findall(r"\d+(?:\.\d+)?", text or "")))


def units_in(text):
    return sorted(set(UNITS_RE.findall(text or "")))


def validate(plan, out_path=None):
    issues, warnings = [], []
    langs = plan.get("languages") or []
    if not langs:
        warnings.append("plan.languages is empty; set the requested language codes from case.json")
    labels = plan.get("labels") or []
    if not labels:
        issues.append("plan.labels is empty")
    seen_ids = set()
    needs_conf = []
    for i, lab in enumerate(labels):
        lid = lab.get("label_id") or f"#{i}"
        if not lid or lid == f"#{i}":
            warnings.append(f"label {i}: missing label_id")
        elif lid in seen_ids:
            issues.append(f"duplicate label_id: {lid}")
        seen_ids.add(lid)
        orig = lab.get("original_text")
        rep = lab.get("replacement") or {}
        bil = lab.get("bilingual") or {}
        if orig is None and not rep and not bil:
            issues.append(f"{lid}: no original_text and no replacement/bilingual text")
        for lang in (langs or list(rep.keys()) or list(bil.keys())):
            txt = rep.get(lang)
            if txt is None and lang in bil:
                txt = bil.get(lang)
            if txt is None or (isinstance(txt, str) and not txt.strip()):
                if lab.get("needs_confirmation"):
                    needs_conf.append({"label_id": lid, "language": lang,
                                       "original_text": orig})
                else:
                    warnings.append(
                        f"{lid}: language '{lang}' has no supplied text; mark "
                        f"needs_confirmation (do not translate yourself)")
                continue
            if orig:
                for d in digits_in(orig):
                    if d not in str(txt):
                        warnings.append(
                            f"{lid}/{lang}: number '{d}' present in original_text but not "
                            f"in replacement (verify the case indeed changes it)")
                for u in units_in(orig):
                    t = str(txt)
                    if not re.search(r"(?<![A-Za-z])" + re.escape(u) + r"(?![A-Za-z])", t) \
                            and u not in t:
                        warnings.append(
                            f"{lid}/{lang}: unit '{u}' present in original but absent in "
                            f"replacement (only expected for unit normalization)")
                for s in symbols_in(orig):
                    if s not in str(txt):
                        warnings.append(f"{lid}/{lang}: symbol '{s}' lost from original")
        if orig:
            for q in QUALIFIERS:
                if q.lower() in orig.lower():
                    combined = " ".join(str(v) for v in (list(rep.values()) +
                                                         list(bil.values())) if v)
                    if q.lower() not in combined.lower() and q.lower() not in ("±",):
                        warnings.append(f"{lid}: qualifier '{q}' in original text not seen "
                                        f"in any replacement (must not delete qualifiers)")
        if orig and rep:
            for lang, txt in rep.items():
                if txt and txt.strip() == orig.strip():
                    warnings.append(f"{lid}/{lang}: replacement identical to original "
                                    f"(no-op or missed correction)")
    summary = {"labels": len(labels), "languages": langs, "issues": issues,
               "warnings": warnings, "needs_confirmation": needs_conf}
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def bilingual(plan):
    langs = plan.get("languages") or []
    rows = []
    for lab in plan.get("labels") or []:
        bil = lab.get("bilingual") or {}
        lid = lab.get("label_id")
        if len(bil) >= 2:
            texts = {k: str(v) for k, v in bil.items() if v}
            parity = {}
            nsets = {k: set(digits_in(v)) for k, v in texts.items()}
            all_digits = set().union(*nsets.values()) if nsets else set()
            ssets = {k: set(symbols_in(v)) for k, v in texts.items()}
            all_syms = set().union(*ssets.values()) if ssets else set()
            for k in texts:
                parity[k] = {"digits": sorted(all_digits - nsets[k]),
                             "symbols": sorted(all_syms - ssets[k])}
            missing = [l for l in langs if l not in texts]
            rows.append({"label_id": lid, "languages": sorted(texts.keys()),
                         "missing_requested": missing, "parity_gaps": parity,
                         "zh": bil.get("zh"), "en": bil.get("en")})
    print(json.dumps({"bilingual_labels": len(rows), "rows": rows},
                     ensure_ascii=False, indent=2))
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("--case", required=True)
    e.add_argument("--out", default="/app/work")
    v = sub.add_parser("validate")
    v.add_argument("--plan", required=True)
    v.add_argument("--out", default=None)
    b = sub.add_parser("bilingual")
    b.add_argument("--plan", required=True)
    a = ap.parse_args()
    try:
        if a.cmd == "extract":
            return extract(a.case, a.out)
        if a.cmd == "validate":
            plan = load(a.plan)
            out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.plan)),
                                        "plan_validation.json")
            validate(plan, out)
            return 0
        if a.cmd == "bilingual":
            return bilingual(load(a.plan))
    except Exception as ex:
        print(f"ERROR: {type(ex).__name__}: {ex}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
