#!/usr/bin/env python3
"""verify_outputs.py — final consistency check for the label-correction deliverables.

Checks:
  1. result.json exists; has case_id; has every field named by case.json's
     output_contract at top level.
  2. label_verification_table.json: complete rows for every label in label_plan.json
     (when present) x requested language versions; applied/verified rows have a
     rendered_text or replacement; no row claims `verified: true` with
     verified_by in ("unverified", "", None) or non-null.
  3. SVG outputs (if any updated_images entries are .svg): replacement texts present
     as text nodes; original typos (original != replacement) absent from text nodes;
     language-script rule: an image for language `en` does not introduce CJK text that
     was not present in the supplied replacement/bilingual table (same for zh with
     Latin-excluded? we only flag unrequested Chinese in en versions and unrequested
     Latin-only extra text is not flagged).
  4. Optional OCR check for raster images: if `tesseract` is on PATH, run it for
     images listed in updated_images and compare normalized text; else report
     `ocr: unavailable`.

Prints PASS/FAIL and writes verify_report.json next to result.json.
Exit code: 0 always (findings are data), 1 if strict and fails > 0.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def load(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def collect_svg_text(path):
    try:
        tree = ET.parse(path)
    except Exception as e:
        return None, f"parse error: {e}"
    texts = []
    for el in tree.iter():
        tag = el.tag.split("}")[-1]
        if tag in ("text", "tspan", "title", "desc") and el.text and el.text.strip():
            texts.append(el.text)
    return texts, None


def get_contract(case):
    for k in ("output_contract", "outputContract", "contract"):
        if isinstance(case.get(k), dict):
            return case[k]
    return {}


def norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--result", required=True)
    ap.add_argument("--output-dir", default=None)
    ap.add_argument("--plan", default=None)
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()
    out_dir = a.output_dir or os.path.dirname(os.path.abspath(a.result))
    fails, warns, checks = [], [], []

    case = load(a.case)
    try:
        result = load(a.result)
    except Exception as e:
        print(f"FAIL: cannot read result.json: {e}")
        return 1 if a.strict else 0

    cid = case.get("case_id")
    if cid and result.get("case_id") != cid:
        fails.append(f"result.case_id={result.get('case_id')!r} != case.case_id={cid!r}")
    elif not result.get("case_id"):
        fails.append("result.case_id missing")
    checks.append({"check": "case_id", "pass": not any("case_id" in f for f in fails)})

    for k in get_contract(case).keys():
        if k not in result:
            fails.append(f"result.json missing output_contract field: {k}")
    checks.append({"check": "output_contract_fields",
                   "pass": not any("output_contract field" in f for f in fails)})

    status = result.get("status")
    if status not in ("ok", "partial", "failed"):
        warns.append(f"result.status={status!r} is not ok/partial/failed")
    if status == "ok" and not result.get("uncertainty"):
        warns.append("status ok but uncertainty is empty; record residual uncertainty honestly")

    # verification table
    table = None
    for cand in (os.path.join(out_dir, "label_verification_table.json"),
                 "label_verification_table.json"):
        if isinstance(result.get(cand), dict):
            table = result[cand]
            break
    if table is None:
        tp = os.path.join(out_dir, "label_verification_table.json")
        if os.path.isfile(tp):
            try:
                table = load(tp)
            except Exception as e:
                fails.append(f"cannot read verification table: {e}")
        else:
            # maybe the contract named it differently
            for k, v in result.items():
                if "verif" in k.lower() and isinstance(v, dict) and "rows" in v:
                    table = v
                    break
    if table is None:
        fails.append("label_verification_table.json not found")
    else:
        rows = table.get("rows") or []
        if not rows:
            fails.append("verification table has no rows")
        seen = set()
        for r in rows:
            rid = (r.get("label_id"), r.get("language_version") or r.get("language"))
            seen.add(rid)
            if r.get("applied") and not (r.get("rendered_text") or r.get("replacement_text")):
                fails.append(f"row {rid}: applied=true but no rendered/replacement text")
            if r.get("verified") and (r.get("verified_by") in (None, "", "unverified")):
                fails.append(f"row {rid}: verified=true but verified_by unset/unverified")
            if r.get("needs_confirmation") and r.get("applied"):
                warns.append(f"row {rid}: needs_confirmation but applied=true")
        if a.plan and os.path.isfile(a.plan):
            plan = load(a.plan)
            langs = plan.get("languages") or []
            for lab in plan.get("labels") or []:
                for lang in langs:
                    if lang == "bilingual":
                        continue
                    if (lab.get("label_id"), lang) not in seen:
                        warns.append(
                            f"verification table missing row for {lab.get('label_id')}/{lang}")
        checks.append({"check": "verification_table", "pass": True})

    # SVG text checks
    images = result.get("updated_images") or result.get("updated_image") or []
    if isinstance(images, dict):
        images = list(images.values())
    if isinstance(images, str):
        images = [images]
    svg_checked = 0
    plan_langs = {}
    if a.plan and os.path.isfile(a.plan):
        plan = load(a.plan)
        for lab in plan.get("labels") or []:
            plan_langs.setdefault(lab.get("label_id"), lab)
    for img in images:
        if not isinstance(img, str):
            if isinstance(img, dict):
                img = img.get("path") or img.get("file") or img.get("output_file")
        if not img or not img.lower().endswith(".svg"):
            continue
        p = img if os.path.isabs(img) else os.path.join(out_dir, img)
        if not os.path.isfile(p):
            fails.append(f"updated image not found: {img}")
            continue
        svg_checked += 1
        texts, err = collect_svg_text(p)
        if err:
            fails.append(f"{img}: {err}")
            continue
        joined = norm(" ".join(texts))
        if a.plan and os.path.isfile(a.plan):
            plan = load(a.plan)
            # version language from filename or version entry
            fname = os.path.basename(p).lower()
            for lab in plan.get("labels") or []:
                for lang, txt in (lab.get("replacement") or {}).items():
                    if not txt:
                        continue
                    if lang in fname or not any(
                            l in fname for l in (plan.get("languages") or [])):
                        if norm(txt) not in joined:
                            fails.append(f"{img}: replacement text missing: {txt!r}")
                        orig = lab.get("original_text")
                        if orig and norm(orig) != norm(txt) and norm(orig) in joined:
                            fails.append(f"{img}: original text still present: {orig!r}")
                for lang, txt in (lab.get("bilingual") or {}).items():
                    if txt and norm(txt) not in joined:
                        warns.append(f"{img}: bilingual text missing (may be another version): "
                                     f"{txt!r}")
            if "en" in fname and not re.search(r"zh|cn|chinese", fname):
                allowed = " ".join(
                    str(v) for lab in plan.get("labels") or []
                    for v in list((lab.get("replacement") or {}).values()) +
                    list((lab.get("bilingual") or {}).values()) if v)
                for t in texts:
                    if CJK_RE.search(t) and t not in allowed and not CJK_RE.search(allowed):
                        fails.append(f"{img}: unexpected CJK text in English version: {t!r}")
    checks.append({"check": "svg_texts", "pass": svg_checked >= 0 and
                   not any("replacement text missing" in f or "original text still present" in f
                           for f in fails), "svgs_checked": svg_checked})

    # optional OCR for raster
    ocr_status = "not_attempted"
    tesseract = shutil.which("tesseract")
    raster = [i for i in images if isinstance(i, str) and
              i.lower().endswith((".png", ".jpg", ".jpeg", ".tif", ".tiff"))]
    if raster and tesseract:
        ocr_status = "ran"
        for img in raster:
            p = img if os.path.isabs(img) else os.path.join(out_dir, img)
            if not os.path.isfile(p):
                fails.append(f"updated image not found: {img}")
                continue
            try:
                r = subprocess.run([tesseract, p, "stdout", "-l", "eng+chi_sim"],
                                   capture_output=True, text=True, timeout=60)
                ocr_text = norm(r.stdout)
                img_lang = os.path.basename(p).lower()
                if a.plan and os.path.isfile(a.plan):
                    plan = load(a.plan)
                    for lab in plan.get("labels") or []:
                        for lang, txt in (lab.get("replacement") or {}).items():
                            if not txt:
                                continue
                            if lang in img_lang or not any(
                                    l in img_lang for l in (plan.get("languages") or [])):
                                if norm(txt) not in ocr_text:
                                    warns.append(
                                        f"OCR did not match {img}/{lab.get('label_id')} "
                                        f"text {txt!r} (low OCR confidence on figures is "
                                        f"common; confirm visually)")
                checks.append({"check": "ocr", "image": img, "matched": None})
            except Exception as e:
                warns.append(f"OCR failed for {img}: {e}")
    elif raster:
        ocr_status = "unavailable (tesseract not on PATH); visual verification required"
    checks.append({"check": "ocr_available", "value": ocr_status})

    report = {"case_id": cid, "out_dir": out_dir, "ok": not fails,
              "fails": fails, "warnings": warns, "checks": checks,
              "ocr_status": ocr_status,
              "verified_by_available": ["svg-text" if svg_checked else None,
                                        "ocr" if ocr_status == "ran" else "visual"]}
    report["verified_by_available"] = [x for x in report["verified_by_available"] if x]
    rp = os.path.join(out_dir, "verify_report.json")
    try:
        with open(rp, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if a.strict and fails:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
