#!/usr/bin/env python3
"""run_example.py — EXAMPLE ONLY wiring on the synthetic examples/example_case.json.

Demonstrates the full pipeline end to end without any hidden case:
  inspect_case -> label_plan (authored from the example) -> validate -> bilingual check
  -> layout_check -> toy SVG per requested language -> verification table -> result.json
  -> verify_outputs --strict
Outputs go to examples/demo_output/ (illustrative; must not be uploaded as an answer).
Run with: python3 scripts/run_example.py [--skill-dir <this skill dir>]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SKILL = os.path.dirname(HERE)


def py(*args):
    r = subprocess.run([sys.executable] + list(args), capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def wrap_svg_text(text, max_chars):
    return textwrap.wrap(text, max_chars, break_long_words=False, break_on_hyphens=False) or [text]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill-dir", default=DEFAULT_SKILL)
    a = ap.parse_args()
    skill = a.skill_dir
    case_path = os.path.join(skill, "examples", "example_case.json")
    demo = os.path.join(skill, "examples", "demo_output")
    if os.path.isdir(demo):
        shutil.rmtree(demo)
    os.makedirs(demo, exist_ok=True)
    work = os.path.join(demo, "work")
    out = os.path.join(demo, "output")
    os.makedirs(work, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    with open(case_path, "r", encoding="utf-8") as f:
        case = json.load(f)
    cid = case["case_id"]
    fonts = case["font_requirements"]
    W, H = case["figure_size_px"]
    langs = case["requested_languages"]

    # 1. inspect
    rc, log = py(os.path.join(skill, "scripts", "inspect_case.py"),
                 "--case", case_path, "--out", work)
    print("[inspect]", rc, log.splitlines()[:4])
    assert rc == 0

    # 2. author label_plan.json from the case (as the agent would)
    labels = []
    for lab in case["labels"]:
        labels.append({
            "label_id": lab["label_id"],
            "object_id": lab["object_id"],
            "object_desc": lab["object_desc"],
            "position": lab["position"],
            "original_text": lab["original_text"],
            "replacement": {l: lab.get(l) for l in langs},
            "bilingual": lab.get("bilingual"),
            "issue": lab["issue"],
            "font_size_pt": fonts["default_pt"],
        })
    plan = {
        "case_id": cid,
        "languages": langs,
        "versions": [
            {"version_id": "en", "label": "English version",
             "output_file": "figure_en.svg", "bilingual": False},
            {"version_id": "zh", "label": "Chinese version",
             "output_file": "figure_zh.svg", "bilingual": False},
        ],
        "fonts": fonts,
        "figure_size_px": [W, H],
        "labels": labels,
    }
    plan_path = os.path.join(work, "label_plan.json")
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)

    # 3. validate + bilingual
    rc, log = py(os.path.join(skill, "scripts", "label_plan.py"),
                 "validate", "--plan", plan_path,
                 "--out", os.path.join(work, "plan_validation.json"))
    print("[validate]", rc, log[:400].replace("\n", " "))
    rc, log = py(os.path.join(skill, "scripts", "label_plan.py"),
                 "bilingual", "--plan", plan_path)
    print("[bilingual]", rc, log[:300].replace("\n", " "))

    # 4. layout check
    rc, log = py(os.path.join(skill, "scripts", "layout_check.py"),
                 "--plan", plan_path, "--out", os.path.join(work, "layout_report.json"))
    print("[layout]", rc, log.strip()[:400].replace("\n", " "))
    layout_ok = json.load(open(os.path.join(work, "layout_report.json"), encoding="utf-8"))["ok"]

    # 5. toy SVG per requested language (vector text edit approach)
    fig_dir = os.path.join(out, "figures")
    os.makedirs(fig_dir, exist_ok=True)
    updated = []
    for v in plan["versions"]:
        lang = v["version_id"]
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
                 f'viewBox="0 0 {W} {H}" font-family="{esc(fonts["latin_family"])}, '
                 f'{esc(fonts["cjk_family"])}" font-size="{fonts["default_pt"] * 96 / 72:.1f}">',
                 f'<rect x="0" y="0" width="{W}" height="{H}" fill="#ffffff"/>',
                 f'<rect x="300" y="60" width="160" height="24" fill="#2a6fb0"/>',
                 f'<rect x="120" y="140" width="150" height="24" fill="#9ecae1"/>']
        for lab in plan["labels"]:
            t = (lab.get("replacement") or {}).get(lang) or ""
            if not t:
                continue
            pos = lab["position"]
            lines = wrap_svg_text(t, max(10, int(pos["w"] / (fonts["default_pt"] * 0.62))))
            lh = fonts["default_pt"] * 96 / 72 * fonts.get("line_height_ratio", 1.15)
            for i, line in enumerate(lines):
                if i * lh > pos["h"]:
                    break
                parts.append(f'<text x="{pos["x"]}" y="{pos["y"] + (i + 0.8) * lh:.1f}" '
                             f'fill="#111111">{esc(line)}</text>')
        parts.append("</svg>")
        fname = v["output_file"]
        with open(os.path.join(fig_dir, fname), "w", encoding="utf-8") as f:
            f.write("\n".join(parts))
        updated.append("figures/" + fname)

    # 6. verification table
    rows = []
    for lab in plan["labels"]:
        for lang in langs:
            t = (lab.get("replacement") or {}).get(lang)
            rows.append({
                "label_id": lab["label_id"], "object": lab.get("object_desc"),
                "position": json.dumps(lab["position"], ensure_ascii=False),
                "original_text": lab["original_text"], "replacement_text": t,
                "language_version": lang, "issue": lab["issue"],
                "applied": bool(t), "rendered_text": t,
                "font": fonts["latin_family"] if lang == "en" else fonts["cjk_family"],
                "font_size_pt": fonts["default_pt"],
                "wrap_lines": wrap_svg_text(t or "", max(10, int(lab["position"]["w"] /
                                                               (fonts["default_pt"] * 0.62)))),
                "verified_by": "svg-text", "verified": bool(t), "note": "",
            })
    table = {"schema_version": "1.0", "case_id": cid,
             "columns": ["label_id", "object", "position", "original_text",
                         "replacement_text", "language_version", "issue", "applied",
                         "rendered_text", "font", "font_size_pt", "wrap_lines",
                         "verified_by", "verified", "note"],
             "rows": rows,
             "summary": {"total": len(rows), "applied": sum(r["applied"] for r in rows),
                         "verified": sum(r["verified"] for r in rows),
                         "needs_confirmation": 0}}
    with open(os.path.join(out, "label_verification_table.json"), "w", encoding="utf-8") as f:
        json.dump(table, f, ensure_ascii=False, indent=2)

    # 7. result.json
    result = {
        "case_id": cid,
        "_example": "EXAMPLE ONLY — synthetic demo output, not an official case result",
        "updated_images": updated,
        "label_verification_table": "label_verification_table.json",
        "requested_languages": langs,
        "languages_produced": langs,
        "status": "ok" if layout_ok else "partial",
        "status_reason": "toy SVG per requested language rendered with supplied text; "
                         "verification by SVG text-node inspection (no raster rendering "
                         "or OCR in this demo)",
        "sources": {
            "case": os.path.basename(case_path),
            "case_id": cid,
            "note": "synthetic example; real cases come from /input/case.json",
        },
        "uncertainty": [
            "Demo output only; fonts not actually rasterized, SVG text nodes checked.",
            "layout_check width estimation is approximate (PIL default font metrics or heuristic).",
        ],
        "evidence": ["work/case_map.json", "work/label_plan.json",
                     "work/plan_validation.json", "work/layout_report.json"],
        "change_record": [
            {"label_id": r["label_id"], "language": r["language_version"],
             "original_text": r["original_text"], "new_text": r["replacement_text"],
             "issue": r["issue"], "method": "svg-text"}
            for r in rows
        ],
    }
    result_path = os.path.join(out, "result.json")
    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    # 8. verify (non-strict here; strict is run separately to show exit code)
    rc, log = py(os.path.join(skill, "scripts", "verify_outputs.py"),
                 "--case", case_path, "--result", result_path,
                 "--output-dir", out, "--plan", plan_path, "--strict")
    print("[verify]", rc)
    print(log[-1200:])
    ok = rc == 0
    print("VERDICT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
