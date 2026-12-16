#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""deck_tools.py - inspect / audit / render / diff PowerPoint decks.

Designed for a Skill runtime: python-pptx is used when present; when it is missing the
tool does NOT crash - it writes an honest report (status='unavailable') and exits 0.
All sub-commands write machine-readable JSON next to a Markdown summary.

Usage:
  python deck_tools.py inspect --deck deck.pptx [--out work/deck_inspect]
  python deck_tools.py audit   --deck deck.pptx [--slides work/slides.json]
                               [--source work/extract/paper.txt] [--max-slides 12]
                               [--min-body-pt 12] [--out work/deck_audit]
  python deck_tools.py render  --deck deck.pptx --out-dir output/rendered [--dpi 110]
                               [--backend auto|soffice|powerpoint]
  python deck_tools.py diff    --old v1.pptx --new v2.pptx [--out work/deck_diff]
  python deck_tools.py text    --deck deck.pptx [--out work/deck_text.json]

Exit codes: 0 by default even when checks fail (the report carries the verdict);
2 only when --strict is passed and a structural error was found.
"""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile

EMU_PER_IN = 914400
EMU_PER_PT = 12700
CJK_RANGES = ((0x3000, 0x9FFF), (0xF900, 0xFAFF), (0xFF00, 0xFFEF), (0x20000, 0x3FFFF))


def eprint(*a):
    print(*a, file=sys.stderr)


def write_json(path, obj):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2, allow_nan=False)
    os.replace(tmp, path)


def write_text(path, text):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def emu_to_in(v):
    return None if v is None else round(v / EMU_PER_IN, 3)


def emu_to_pt(v):
    return None if v is None else round(v / EMU_PER_PT, 1)


def is_cjk(ch):
    o = ord(ch)
    return any(a <= o <= b for a, b in CJK_RANGES)


def text_em_width(text):
    """Approximate rendered width in em units (CJK=1em, Latin ~0.5em)."""
    w = 0.0
    for ch in text:
        if ch == "\t":
            w += 2.0
        elif ch == " ":
            w += 0.30
        elif ord(ch) < 128:
            if ch.isupper():
                w += 0.62
            elif ch in "ilI.,;:'|!()[]":
                w += 0.30
            elif ch in "mwMW@%":
                w += 0.85
            else:
                w += 0.52
        elif is_cjk(ch):
            w += 1.0
        elif ch in "\u2013\u2014\u2018\u2019\u201c\u201d\u2026\u2022\u00b7":
            w += 0.60
        else:
            w += 0.60
    return w


def _default_font_pt(shape, is_title=False):
    if is_title:
        return 28.0
    return 18.0


def estimate_overflow(shape, safety=1.04):
    """Heuristic text-fit estimate for a shape with a text frame.

    Returns dict(ratio, est_height_pt, avail_height_pt, est_lines, font_pt, wrapped).
    ratio > 1 means estimated text height exceeds the available text-area height.
    The estimate is deliberately conservative (labeled as heuristic everywhere).
    """
    out = {"ratio": 0.0, "est_height_pt": 0.0, "avail_height_pt": 0.0,
           "est_lines": 0, "font_pt": None, "text_chars": 0}
    try:
        if not shape.has_text_frame:
            return out
        tf = shape.text_frame
        width = shape.width or 0
        height = shape.height or 0
        ml = tf.margin_left if tf.margin_left is not None else 91440
        mr = tf.margin_right if tf.margin_right is not None else 91440
        mt = tf.margin_top if tf.margin_top is not None else 45720
        mb = tf.margin_bottom if tf.margin_bottom is not None else 45720
        avail_w = max(10.0, (width - ml - mr) / EMU_PER_PT)
        avail_h = max(10.0, (height - mt - mb) / EMU_PER_PT)
        is_title = False
        try:
            if shape.is_placeholder:
                is_title = "TITLE" in str(shape.placeholder_format.type).upper()
        except Exception:
            pass
        default_pt = _default_font_pt(shape, is_title)
        total = 0.0
        lines_total = 0
        chars_total = 0
        used_sizes = []
        for para in tf.paragraphs:
            ptext = "".join(r.text for r in para.runs) if para.runs else para.text
            sizes = [r.font.size.pt for r in para.runs if r.font.size is not None]
            if para.font is not None and para.font.size is not None:
                sizes.append(para.font.size.pt)
            size = max(sizes) if sizes else default_pt
            used_sizes.append(size)
            level = para.level or 0
            para_w = max(30.0, avail_w - level * 14.0)
            if not ptext.strip():
                total += size * 1.2
                lines_total += 1
                continue
            em = text_em_width(ptext) * safety
            nlines = max(1, int(math.ceil(em * size / para_w)))
            sb = para.space_before.pt if para.space_before is not None else 0.0
            sa = para.space_after.pt if para.space_after is not None else 0.0
            total += nlines * size * 1.2 + sb + sa
            lines_total += nlines
            chars_total += len(ptext)
        out.update({"ratio": round(total / avail_h, 3),
                    "est_height_pt": round(total, 1),
                    "avail_height_pt": round(avail_h, 1),
                    "est_lines": lines_total,
                    "font_pt": round(max(used_sizes), 1) if used_sizes else default_pt,
                    "text_chars": chars_total})
    except Exception as exc:  # never let estimation kill a run
        out["error"] = str(exc)
    return out


# ---------------------------------------------------------------- theme helpers

def theme_info(path):
    """Read theme fonts and colors from the package zip with the standard library."""
    info = {"major_font": None, "minor_font": None, "major_ea": None, "minor_ea": None,
            "colors": {}, "theme_part": None}
    try:
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if re.match(r"ppt/theme/theme\d+\.xml$", n)]
            if not names:
                return info
            name = sorted(names)[0]
            xml = z.read(name).decode("utf-8", "replace")
            info["theme_part"] = name
            m = re.search(r"<a:majorFont>(.*?)</a:majorFont>", xml, re.S)
            if m:
                lm = re.search(r'<a:latin typeface="([^"]*)"', m.group(1))
                em = re.search(r'<a:ea typeface="([^"]*)"', m.group(1))
                info["major_font"] = lm.group(1) if lm else None
                info["major_ea"] = em.group(1) if em else None
            m = re.search(r"<a:minorFont>(.*?)</a:minorFont>", xml, re.S)
            if m:
                lm = re.search(r'<a:latin typeface="([^"]*)"', m.group(1))
                em = re.search(r'<a:ea typeface="([^"]*)"', m.group(1))
                info["minor_font"] = lm.group(1) if lm else None
                info["minor_ea"] = em.group(1) if em else None
            m = re.search(r"<a:clrScheme[^>]*>(.*?)</a:clrScheme>", xml, re.S)
            if m:
                for cname, cval in re.findall(
                        r'<a:(dk1|lt1|dk2|lt2|accent1|accent2|accent3|accent4|accent5|accent6|hlink|folHlink)>(.*?)</a:\1>',
                        m.group(1), re.S):
                    vm = re.search(r'(?:val|lastClr)="([0-9A-Fa-f]{6})"', cval)
                    info["colors"][cname] = vm.group(1) if vm else None
    except Exception as exc:
        info["error"] = str(exc)
    return info


# ---------------------------------------------------------------- inspect

def _shape_kind(shape):
    try:
        st = shape.shape_type
        return str(st).split(".")[-1] if st is not None else "UNKNOWN"
    except Exception:
        return "UNKNOWN"


def inspect_deck(path):
    report = {"status": "ok", "deck": os.path.abspath(path), "issues": []}
    if not os.path.isfile(path):
        report.update({"status": "error", "issues": ["deck_not_found: " + path]})
        return report
    report["file_bytes"] = os.path.getsize(path)
    report["sha256"] = sha256_file(path)
    report["theme"] = theme_info(path)
    try:
        from pptx import Presentation  # noqa
    except Exception as exc:
        report.update({"status": "unavailable",
                       "issues": ["python_pptx_missing: " + str(exc)]})
        return report
    try:
        prs = Presentation(path)
        report["slide_size"] = {
            "width_in": emu_to_in(prs.slide_width), "height_in": emu_to_in(prs.slide_height),
            "width_emu": int(prs.slide_width or 0), "height_emu": int(prs.slide_height or 0),
            "aspect": round((prs.slide_width or 1) / float(prs.slide_height or 1), 4)}
        masters = []
        for mi, master in enumerate(prs.slide_masters):
            layouts = []
            for layout in master.slide_layouts:
                phs = []
                for ph in layout.placeholders:
                    try:
                        pht = ph.placeholder_format.type
                        phs.append({"idx": ph.placeholder_format.idx, "type": str(pht),
                                    "name": ph.name,
                                    "left_in": emu_to_in(ph.left), "top_in": emu_to_in(ph.top),
                                    "width_in": emu_to_in(ph.width),
                                    "height_in": emu_to_in(ph.height)})
                    except Exception as exc:
                        phs.append({"name": getattr(ph, "name", "?"), "error": str(exc)})
                layouts.append({"name": layout.name, "placeholder_count": len(phs),
                                "placeholders": phs})
            masters.append({"index": mi, "name": getattr(master, "name", "Master %d" % (mi + 1)),
                            "layout_count": len(layouts), "layouts": layouts})
        report["masters"] = masters
        slides = []
        inv = {"fonts": {}, "font_sizes": {}, "image_count": 0, "total_text_chars": 0,
               "notes_count": 0}
        for si, slide in enumerate(prs.slides, 1):
            srec = {"index": si, "layout": None, "shapes": [], "notes_text": "",
                    "notes_chars": 0, "overflow_risks": [], "images": []}
            try:
                srec["layout"] = slide.slide_layout.name
            except Exception:
                pass
            for shape in slide.shapes:
                rec = {"id": shape.shape_id, "name": shape.name, "kind": _shape_kind(shape),
                       "left_in": emu_to_in(shape.left), "top_in": emu_to_in(shape.top),
                       "width_in": emu_to_in(shape.width), "height_in": emu_to_in(shape.height)}
                try:
                    if shape.is_placeholder:
                        rec["placeholder"] = True
                        rec["placeholder_idx"] = shape.placeholder_format.idx
                        rec["placeholder_type"] = str(shape.placeholder_format.type)
                except Exception:
                    pass
                if shape.has_text_frame:
                    txt = shape.text_frame.text
                    rec["text_chars"] = len(txt)
                    rec["text_preview"] = txt[:160].replace("\n", " / ")
                    inv["total_text_chars"] += len(txt)
                    fonts = set()
                    sizes = set()
                    for p in shape.text_frame.paragraphs:
                        for r in p.runs:
                            if r.font.name:
                                fonts.add(r.font.name)
                            if r.font.size is not None:
                                sizes.add(round(r.font.size.pt, 1))
                    rec["fonts"] = sorted(fonts)
                    rec["font_sizes_pt"] = sorted(sizes)
                    for f in fonts:
                        inv["fonts"][f] = inv["fonts"].get(f, 0) + 1
                    for s in sizes:
                        inv["font_sizes"][str(s)] = inv["font_sizes"].get(str(s), 0) + 1
                    est = estimate_overflow(shape)
                    rec["overflow_estimate"] = est
                    if est.get("ratio", 0) > 1.05:
                        srec["overflow_risks"].append({
                            "shape": shape.name, "ratio": est["ratio"],
                            "font_pt": est.get("font_pt")})
                if shape.has_table:
                    tbl = shape.table
                    rec["table"] = {"rows": len(tbl.rows), "cols": len(tbl.columns),
                                    "first_row": [c.text[:40] for c in tbl.rows[0].cells]}
                try:
                    st = str(shape.shape_type)
                    if "PICTURE" in st and hasattr(shape, "image"):
                        img = shape.image
                        iw, ih = img.size
                        rec["image"] = {
                            "px_width": iw, "px_height": ih,
                            "format": str(getattr(img, "ext", "")),
                            "sha1": getattr(img, "sha1", None),
                            "aspect_src": round(iw / float(ih), 4) if ih else None,
                            "aspect_shape": round((shape.width or 1) / float(shape.height or 1), 4)
                            if shape.height else None,
                            "blob_bytes": len(img.blob)}
                        inv["image_count"] += 1
                        srec["images"].append(rec["image"])
                except Exception as exc:
                    rec["image_error"] = str(exc)
                srec["shapes"].append(rec)
            try:
                if slide.has_notes_slide:
                    nt = slide.notes_slide.notes_text_frame.text if slide.notes_slide.notes_text_frame else ""
                    srec["notes_text"] = nt
                    srec["notes_chars"] = len(nt)
                    if nt.strip():
                        inv["notes_count"] += 1
            except Exception as exc:
                srec["notes_error"] = str(exc)
            slides.append(srec)
        report["slides"] = slides
        report["slide_count"] = len(slides)
        report["inventory"] = inv
    except Exception as exc:
        report.update({"status": "error", "issues": ["inspect_failed: " + repr(exc)]})
    return report


def inspect_markdown(rep):
    lines = ["# Deck inspection", ""]
    lines.append("- deck: `%s`" % rep.get("deck"))
    lines.append("- status: **%s**" % rep.get("status"))
    for issue in rep.get("issues", []):
        lines.append("- issue: " + issue)
    if rep.get("slide_size"):
        ss = rep["slide_size"]
        lines.append("- slide size: %.2f x %.2f in (aspect %.3f)" % (
            ss["width_in"], ss["height_in"], ss["aspect"]))
    th = rep.get("theme") or {}
    lines.append("- theme fonts: major=%s ea=%s ; minor=%s ea=%s" % (
        th.get("major_font"), th.get("major_ea"), th.get("minor_font"), th.get("minor_ea")))
    if rep.get("masters"):
        lines.append("")
        lines.append("## Masters and layouts")
        for m in rep["masters"]:
            lines.append("### Master %d: %s (%d layouts)" % (
                m["index"], m["name"], m["layout_count"]))
            for lo in m["layouts"]:
                desc = ", ".join("%s[idx=%s,%s]" % (p.get("name"), p.get("idx"), p.get("type"))
                                 for p in lo["placeholders"])
                lines.append("- **%s** (placeholders=%d): %s" % (
                    lo["name"], lo["placeholder_count"], desc or "-"))
    if rep.get("slides"):
        lines.append("")
        lines.append("## Slides (%d)" % rep["slide_count"])
        for s in rep["slides"]:
            lines.append("### Slide %d - layout=%s, shapes=%d, notes=%d chars" % (
                s["index"], s["layout"], len(s["shapes"]), s["notes_chars"]))
            for sh in s["shapes"]:
                line = "  - %s [%s] %.2f,%.2f %.2fx%.2f in" % (
                    sh["name"], sh["kind"], sh.get("left_in") or 0, sh.get("top_in") or 0,
                    sh.get("width_in") or 0, sh.get("height_in") or 0)
                if sh.get("text_preview"):
                    line += " | text(%d): %s" % (sh.get("text_chars", 0), sh["text_preview"][:100])
                if sh.get("overflow_estimate", {}).get("ratio", 0) > 1.05:
                    line += " | OVERFLOW_EST ratio=%.2f" % sh["overflow_estimate"]["ratio"]
                if sh.get("image"):
                    line += " | image %dx%d %s" % (
                        sh["image"]["px_width"], sh["image"]["px_height"],
                        sh["image"].get("format"))
                if sh.get("table"):
                    line += " | table %dx%d" % (sh["table"]["rows"], sh["table"]["cols"])
                lines.append(line)
            if s.get("notes_text"):
                lines.append("  - notes: " + s["notes_text"][:180].replace("\n", " / "))
        inv = rep.get("inventory", {})
        lines.append("")
        lines.append("## Inventory")
        lines.append("- fonts: %s" % json.dumps(inv.get("fonts", {}), ensure_ascii=False))
        lines.append("- font sizes: %s" % json.dumps(inv.get("font_sizes", {}), ensure_ascii=False))
        lines.append("- images: %d, notes on %d slides, total text chars: %d" % (
            inv.get("image_count", 0), inv.get("notes_count", 0),
            inv.get("total_text_chars", 0)))
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- audit

def _norm_ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


def _jaccard(a, b):
    sa = set(re.findall(r"[\w\u4e00-\u9fff]+", (a or "").lower()))
    sb = set(re.findall(r"[\w\u4e00-\u9fff]+", (b or "").lower()))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / float(len(sa | sb))


def _locator_list(entry):
    for key in ("source_locators", "sources", "evidence", "locators", "citations"):
        if key in entry and entry[key]:
            val = entry[key]
            if isinstance(val, str):
                return [val]
            if isinstance(val, list):
                out = []
                for item in val:
                    if isinstance(item, str):
                        out.append(item)
                    elif isinstance(item, dict):
                        out.append(str(item.get("locator") or item.get("source") or
                                       item.get("ref") or item.get("cite") or item))
                    else:
                        out.append(str(item))
                return out
    return []


def _extract_numbers(text):
    nums = []
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d[\d,]*(?:\.\d+)?)\s*(%|‰|×|倍)?", text or ""):
        raw = m.group(1)
        pct = m.group(2) or ""
        digits = raw.replace(",", "")
        try:
            val = float(digits)
        except Exception:
            continue
        # skip trivially small enumeration digits without decimal/percent
        if "." not in digits and val < 10 and not pct:
            continue
        nums.append({"raw": raw, "pct": pct, "digits": digits,
                     "context": _norm_ws(text[max(0, m.start() - 25):m.end() + 15])})
    return nums


def audit_deck(path, slides_json=None, source_text=None, max_slides=None,
               min_body_pt=12.0, template_layouts=False):
    rep = inspect_deck(path)
    audit = {"status": rep.get("status"), "deck": rep.get("deck"), "issues": [],
             "counts": {"error": 0, "warning": 0, "info": 0},
             "checks": {}, "source_checked": bool(source_text),
             "slides_json_checked": bool(slides_json)}
    if rep.get("status") != "ok":
        audit["issues"].append({"severity": "error", "code": "deck_unreadable",
                                "message": "; ".join(rep.get("issues", []))})
        audit["counts"]["error"] += 1
        return audit

    def add(sev, code, slide, shape, message):
        audit["issues"].append({"severity": sev, "code": code, "slide": slide,
                                "shape": shape, "message": message})
        audit["counts"][sev] += 1

    slide_w = rep["slide_size"]["width_emu"]
    slide_h = rep["slide_size"]["height_emu"]
    tol = int(0.02 * EMU_PER_IN)
    titles = []
    for s in rep["slides"]:
        idx = s["index"]
        has_title_text = False
        for sh in s["shapes"]:
            # empty placeholder check
            if sh.get("placeholder") and not sh.get("text_preview") and \
                    not sh.get("image") and sh.get("placeholder_type") != "PICTURE (18)":
                if "DATE" not in sh.get("placeholder_type", "") and \
                        "FOOTER" not in sh.get("placeholder_type", "") and \
                        "SLIDE_NUMBER" not in sh.get("placeholder_type", ""):
                    add("warning", "empty_placeholder", idx, sh["name"],
                        "placeholder has no text: " + str(sh.get("placeholder_type")))
            # bounds
            try:
                l = sh.get("left_in") or 0
                t = sh.get("top_in") or 0
                w = sh.get("width_in") or 0
                h = sh.get("height_in") or 0
                sl = (sh.get("left_in") or 0) * EMU_PER_IN
                st_ = (sh.get("top_in") or 0) * EMU_PER_IN
                sw = (sh.get("width_in") or 0) * EMU_PER_IN
                shh = (sh.get("height_in") or 0) * EMU_PER_IN
                if sl < -tol or st_ < -tol or sl + sw > slide_w + tol or st_ + shh > slide_h + tol:
                    add("error", "out_of_bounds", idx, sh["name"],
                        "shape box (%.2f,%.2f,%.2f,%.2f in) exceeds slide (%.2fx%.2f in); "
                        "w/h=%s/%s" % (l, t, w, h, l + w, t + h))
            except Exception:
                pass
            # overflow
            est = sh.get("overflow_estimate") or {}
            if est.get("ratio", 0) > 1.08:
                sev = "error" if (est.get("font_pt") or 0) >= min_body_pt else "warning"
                add(sev, "overflow_risk", idx, sh["name"],
                    "estimated text height %.0fpt vs available %.0fpt (ratio %.2f, font %.1fpt); "
                    "heuristic, verify in rendered output" % (
                        est.get("est_height_pt", 0), est.get("avail_height_pt", 0),
                        est.get("ratio", 0), est.get("font_pt") or 0))
            # small fonts
            for sz in sh.get("font_sizes_pt") or []:
                try:
                    if float(sz) < min_body_pt:
                        add("warning", "small_font", idx, sh["name"],
                            "explicit font size %.1fpt < %.1fpt" % (float(sz), min_body_pt))
                except Exception:
                    pass
            # image checks
            img = sh.get("image")
            if img:
                a_src = img.get("aspect_src")
                a_shp = img.get("aspect_shape")
                if a_src and a_shp and abs(a_shp - a_src) / a_src > 0.03:
                    add("error", "image_aspect_distorted", idx, sh["name"],
                        "placed aspect %.3f vs source aspect %.3f (%.1f%% distortion)" % (
                            a_shp, a_src, abs(a_shp - a_src) / a_src * 100))
                if img.get("px_width", 0) and (sh.get("width_in") or 0) > 0:
                    need_px = (sh.get("width_in") or 0) * 96.0
                    if img["px_width"] < need_px * 0.5:
                        add("warning", "low_res_image", idx, sh["name"],
                            "source image %dpx wide for a %.2fin-wide box (effective ~%d dpi)" % (
                                img["px_width"], sh.get("width_in") or 0,
                                int(img["px_width"] / max(0.01, sh.get("width_in") or 0.01))))
            # title detection
            txt = sh.get("text_preview") or ""
            if txt and ("TITLE" in str(sh.get("placeholder_type", "")) or
                        (sh.get("top_in") is not None and sh.get("top_in") < 1.6 and
                         (sh.get("font_sizes_pt") or [0]) and
                         max(sh.get("font_sizes_pt") or [0]) >= 22)):
                has_title_text = True
                if sh.get("placeholder_type", "").startswith("TITLE"):
                    titles.append((idx, _norm_ws(txt)))
        # notes checks
        notes = s.get("notes_text") or ""
        if not notes.strip():
            add("warning", "missing_notes", idx, None,
                "slide has no speaker notes (notes should add transition/evidence, not echo text)")
        else:
            slide_text = " ".join((sh.get("text_preview") or "") for sh in s["shapes"])
            jac = _jaccard(notes, slide_text)
            if jac > 0.75 and len(notes.split()) > 8:
                add("warning", "notes_echo_slide", idx, None,
                    "notes overlap slide text heavily (Jaccard %.2f); add narrative, transition, "
                    "expected questions instead of repeating bullets" % jac)
        if not has_title_text:
            add("warning", "no_title_detected", idx, None,
                "no title-like text found on this slide (check it still carries a claim)")
    if max_slides is not None and rep["slide_count"] > max_slides:
        add("warning", "slide_count_exceeds_limit", None, None,
            "deck has %d slides > requested max %d" % (rep["slide_count"], max_slides))
    # duplicate titles
    seen = {}
    for idx, t in titles:
        if t and len(t) > 4:
            seen.setdefault(t.lower(), []).append(idx)
    for t, idxs in seen.items():
        if len(idxs) > 1:
            add("warning", "duplicate_title", idxs, None,
                "same title on slides %s: %r" % (idxs, t[:80]))
    # images required?
    if rep.get("inventory", {}).get("image_count", 0) == 0:
        add("info", "no_images", None, None,
            "deck contains no images; if the paper has figures, check they are cited/embedded")
    audit["checks"]["slide_count"] = rep["slide_count"]
    audit["checks"]["layout_names"] = sorted({s.get("layout") for s in rep["slides"]
                                              if s.get("layout")})
    audit["checks"]["fonts_used"] = rep.get("inventory", {}).get("fonts", {})
    audit["checks"]["theme"] = rep.get("theme", {})

    # slides.json evidence/locator check
    if slides_json:
        try:
            sj = json.load(open(slides_json, encoding="utf-8"))
            entries = sj.get("slides") if isinstance(sj, dict) else sj
            if isinstance(entries, dict):
                entries = list(entries.values())
            if not isinstance(entries, list):
                raise ValueError("slides json must be a list or {'slides': [...]}")
            mapping = {}
            for pos, ent in enumerate(entries, 1):
                if not isinstance(ent, dict):
                    continue
                k = ent.get("slide") or ent.get("slide_index") or ent.get("index") or pos
                try:
                    k = int(k)
                except Exception:
                    k = pos
                mapping[k] = ent
            loc_count = 0
            for idx in range(1, rep["slide_count"] + 1):
                ent = mapping.get(idx)
                if ent is None:
                    add("error", "evidence_missing_slide", idx, None,
                        "slides.json has no entry for slide %d" % idx)
                    continue
                locs = _locator_list(ent)
                if not locs:
                    add("error", "locator_missing", idx, None,
                        "slide %d has no source locator in slides.json" % idx)
                else:
                    loc_count += len(locs)
                for loc in locs:
                    if source_text and re.search(r"(Fig(?:ure)?\.?\s*\d+|表\s*\d+|Table\s*\d+)",
                                                 loc, re.I):
                        for fig in re.findall(r"Fig(?:ure)?\.?\s*(\d+)", loc, re.I):
                            if not re.search(r"Fig(?:ure)?\.?\s*%s\b" % fig, source_text, re.I):
                                add("error", "citation_figure_not_in_source", idx, None,
                                    "locator mentions Fig %s but source text has no such figure" % fig)
                        for tab in re.findall(r"Table\s*(\d+)", loc, re.I):
                            if not re.search(r"Table\s*%s\b" % tab, source_text, re.I):
                                add("error", "citation_table_not_in_source", idx, None,
                                    "locator mentions Table %s but source text has no such table" % tab)
            audit["checks"]["locator_count"] = loc_count
        except Exception as exc:
            add("error", "slides_json_unreadable", None, None, repr(exc))

    # numeric consistency against source text
    if source_text:
        src = source_text
        compact = re.sub(r"\s+", "", src).replace(",", "")
        for s in rep["slides"]:
            for sh in s["shapes"]:
                txt = sh.get("text_preview") or ""
                if not txt:
                    continue
                for num in _extract_numbers(txt):
                    d = num["digits"]
                    variants = [num["raw"], d, num["raw"].replace(",", "")]
                    found = any(v and (v in src or v.replace(" ", "") in src or
                                       v.replace(",", "") in compact) for v in variants)
                    if not found:
                        add("warning", "number_not_found_in_source", s["index"], sh["name"],
                            "number %s%s not found in extracted source text (context: %s); "
                            "verify or mark as derived" % (
                                num["raw"], num["pct"], num["context"][:80]))
    return audit


def audit_markdown(audit):
    lines = ["# Deck audit", ""]
    lines.append("- deck: `%s`" % audit.get("deck"))
    lines.append("- status: **%s**" % audit.get("status"))
    c = audit.get("counts", {})
    lines.append("- issues: error=%d warning=%d info=%d" % (
        c.get("error", 0), c.get("warning", 0), c.get("info", 0)))
    lines.append("- source checked: %s ; slides.json checked: %s" % (
        audit.get("source_checked"), audit.get("slides_json_checked")))
    lines.append("")
    if not audit.get("issues"):
        lines.append("No issues found by the automated checks. Automated checks do NOT certify "
                     "presentation quality or scientific correctness; still inspect the rendering.")
    for sev in ("error", "warning", "info"):
        items = [i for i in audit.get("issues", []) if i["severity"] == sev]
        if not items:
            continue
        lines.append("## %s" % sev.upper())
        for it in items:
            lines.append("- [%s] slide=%s shape=%s: %s" % (
                it["code"], it.get("slide"), it.get("shape"), it["message"]))
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- text dump

def deck_text(path):
    rep = inspect_deck(path)
    out = {"status": rep.get("status"), "deck": os.path.abspath(path), "slides": []}
    if rep.get("status") != "ok":
        out["issues"] = rep.get("issues")
        return out
    for s in rep["slides"]:
        texts = []
        for sh in s["shapes"]:
            if sh.get("text_preview") or sh.get("text_chars"):
                texts.append({"shape": sh["name"], "placeholder_type": sh.get("placeholder_type"),
                              "text": sh.get("text_preview", "")})
        out["slides"].append({"index": s["index"], "layout": s.get("layout"),
                              "texts": texts, "notes": s.get("notes_text", "")})
    return out


# ---------------------------------------------------------------- diff

def _slide_signature(s):
    shapes = {}
    for sh in s["shapes"]:
        key = "%s|%s" % (sh["name"], sh.get("placeholder_type") or sh["kind"])
        shapes[key] = {"text": _norm_ws(sh.get("text_preview") or ""),
                       "box": (sh.get("left_in"), sh.get("top_in"),
                               sh.get("width_in"), sh.get("height_in")),
                       "image_sha": (sh.get("image") or {}).get("sha1"),
                       "image_px": ((sh.get("image") or {}).get("px_width"),
                                    (sh.get("image") or {}).get("px_height")),
                       "fonts": sh.get("fonts"), "font_sizes": sh.get("font_sizes_pt")}
    title = next((_norm_ws(sh.get("text_preview") or "") for sh in s["shapes"]
                  if "TITLE" in str(sh.get("placeholder_type", ""))), "")
    return {"layout": s.get("layout"), "title": title, "shapes": shapes,
            "notes": _norm_ws(s.get("notes_text") or "")}


def diff_decks(old_path, new_path):
    a = inspect_deck(old_path)
    b = inspect_deck(new_path)
    out = {"status": "ok", "old": os.path.abspath(old_path), "new": os.path.abspath(new_path),
           "old_status": a.get("status"), "new_status": b.get("status"),
           "summary": {}, "slides": [], "major_changes": []}
    if a.get("status") != "ok" or b.get("status") != "ok":
        out["status"] = "unavailable"
        out["issues"] = (a.get("issues") or []) + (b.get("issues") or [])
        return out
    sa = {s["index"]: _slide_signature(s) for s in a["slides"]}
    sb = {s["index"]: _slide_signature(s) for s in b["slides"]}
    n = max(len(sa), len(sb))
    changed = unchanged = 0
    for i in range(1, n + 1):
        if i not in sa:
            out["slides"].append({"slide": i, "change": "added",
                                  "new_title": sb[i]["title"]})
            out["major_changes"].append("slide %d added: %s" % (i, sb[i]["title"][:60]))
            changed += 1
            continue
        if i not in sb:
            out["slides"].append({"slide": i, "change": "removed",
                                  "old_title": sa[i]["title"]})
            out["major_changes"].append("slide %d removed: %s" % (i, sa[i]["title"][:60]))
            changed += 1
            continue
        diffs = []
        if sa[i]["layout"] != sb[i]["layout"]:
            diffs.append({"type": "layout", "old": sa[i]["layout"], "new": sb[i]["layout"]})
        if sa[i]["title"] != sb[i]["title"]:
            diffs.append({"type": "title", "old": sa[i]["title"], "new": sb[i]["title"]})
        for k in sorted(set(sa[i]["shapes"]) | set(sb[i]["shapes"])):
            xa = sa[i]["shapes"].get(k)
            xb = sb[i]["shapes"].get(k)
            if xa is None:
                diffs.append({"type": "shape_added", "shape": k, "new_text": xb["text"]})
            elif xb is None:
                diffs.append({"type": "shape_removed", "shape": k, "old_text": xa["text"]})
            else:
                for field in ("text", "box", "image_sha", "image_px", "font_sizes", "fonts"):
                    if xa.get(field) != xb.get(field):
                        diffs.append({"type": field + "_changed", "shape": k,
                                      "old": xa.get(field), "new": xb.get(field)})
        if sa[i]["notes"] != sb[i]["notes"]:
            diffs.append({"type": "notes_changed", "old_chars": len(sa[i]["notes"]),
                          "new_chars": len(sb[i]["notes"])})
        if diffs:
            changed += 1
            out["slides"].append({"slide": i, "change": "modified", "title": sb[i]["title"],
                                  "diffs": diffs})
            t = [d["type"] for d in diffs]
            out["major_changes"].append("slide %d (%s): %s" % (i, sb[i]["title"][:40],
                                                               ", ".join(sorted(set(t)))))
        else:
            unchanged += 1
            out["slides"].append({"slide": i, "change": "unchanged", "title": sb[i]["title"]})
    out["summary"] = {"old_slides": len(sa), "new_slides": len(sb), "changed": changed,
                      "unchanged": unchanged,
                      "old_sha256": a.get("sha256"), "new_sha256": b.get("sha256")}
    return out


def diff_markdown(d):
    lines = ["# Deck diff", ""]
    lines.append("- old: `%s`" % d.get("old"))
    lines.append("- new: `%s`" % d.get("new"))
    if d.get("status") != "ok":
        lines.append("- status: **%s**" % d.get("status"))
        for i in d.get("issues", []):
            lines.append("- issue: " + i)
        return "\n".join(lines) + "\n"
    s = d["summary"]
    lines.append("- slides: %d -> %d ; changed=%d unchanged=%d" % (
        s["old_slides"], s["new_slides"], s["changed"], s["unchanged"]))
    lines.append("- sha256 old=%s new=%s" % (s["old_sha256"][:16], s["new_sha256"][:16]))
    lines.append("")
    for srec in d["slides"]:
        if srec["change"] == "unchanged":
            lines.append("- slide %d: unchanged (%s)" % (srec["slide"], srec["title"][:60]))
        elif srec["change"] == "added":
            lines.append("- slide %d: ADDED (%s)" % (srec["slide"], srec.get("new_title", "")[:60]))
        elif srec["change"] == "removed":
            lines.append("- slide %d: REMOVED (%s)" % (srec["slide"], srec.get("old_title", "")[:60]))
        else:
            lines.append("- slide %d: MODIFIED (%s)" % (srec["slide"], srec.get("title", "")[:60]))
            for df in srec.get("diffs", []):
                lines.append("    - %s %s" % (df["type"], df.get("shape", "")))
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- render

def find_soffice():
    env = os.environ.get("LIBREOFFICE_PATH")
    cands = []
    if env:
        cands.append(env)
    for name in ("soffice", "libreoffice"):
        p = shutil.which(name)
        if p:
            cands.append(p)
    cands += [
        "/usr/bin/soffice", "/usr/bin/libreoffice", "/usr/lib/libreoffice/program/soffice",
        "/opt/libreoffice/program/soffice", "/snap/bin/libreoffice",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def find_powerpoint():
    cands = [r"C:\Program Files\Microsoft Office\root\Office16\POWERPNT.EXE",
             r"C:\Program Files (x86)\Microsoft Office\root\Office16\POWERPNT.EXE",
             "/Applications/Microsoft PowerPoint.app/Contents/MacOS/Microsoft PowerPoint"]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def _run(cmd, timeout, cwd=None):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout, cwd=cwd)
        return p.returncode, (p.stdout or b"").decode("utf-8", "replace")[-2000:], \
            (p.stderr or b"").decode("utf-8", "replace")[-2000:]
    except subprocess.TimeoutExpired:
        return -9, "", "timeout after %ss" % timeout
    except Exception as exc:
        return -1, "", str(exc)


def pdf_to_png(pdf_path, out_dir, dpi=110, prefix="slide"):
    produced = []
    notes = []
    try:
        import fitz  # type: ignore
        doc = fitz.open(pdf_path)
        for i, page in enumerate(doc, 1):
            pix = page.get_pixmap(dpi=dpi)
            fp = os.path.join(out_dir, "%s-%02d.png" % (prefix, i))
            pix.save(fp)
            produced.append(fp)
        notes.append("png via PyMuPDF (%d pages)" % len(produced))
        return produced, notes
    except Exception as exc:
        notes.append("PyMuPDF unavailable for PDF->PNG: " + str(exc)[:120])
    pdftoppm = shutil.which("pdftoppm")
    if pdftoppm:
        tmpl = os.path.join(out_dir, prefix)
        rc, so, se = _run([pdftoppm, "-png", "-r", str(dpi), pdf_path, tmpl], 300)
        if rc == 0:
            for n in sorted(os.listdir(out_dir)):
                if re.match(re.escape(prefix) + r"-\d+\.png$", n):
                    produced.append(os.path.join(out_dir, n))
            notes.append("png via pdftoppm (%d pages)" % len(produced))
            return produced, notes
        notes.append("pdftoppm failed: " + (se or so)[:160])
    else:
        notes.append("pdftoppm not found")
    return produced, notes


def _powerpoint_to_pdf(deck, out_dir, timeout):
    """Optional Windows fallback: drive PowerPoint COM to export a PDF."""
    ps = shutil.which("powershell") or shutil.which("pwsh")
    if not ps:
        return None, "powershell not found"
    deck_abs = os.path.abspath(deck)
    out_abs = os.path.abspath(out_dir)
    script = (
        "$ErrorActionPreference='Stop'\n"
        "$pp = New-Object -ComObject PowerPoint.Application\n"
        "$pres = $pp.Presentations.Open('%s', $true, $false, $false)\n"
        "$pres.SaveAs('%s', 32)\n"
        "$pres.Close()\n"
        "$pp.Quit()\n" % (deck_abs.replace("'", "''"),
                          os.path.join(out_abs, os.path.splitext(os.path.basename(deck))[0] + ".pdf").replace("'", "''"))
    )
    sp = os.path.join(out_abs, "_pptx_export.ps1")
    try:
        with open(sp, "w", encoding="utf-8") as fh:
            fh.write(script)
        rc, so, se = _run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", sp],
                          timeout)
        try:
            os.remove(sp)
        except Exception:
            pass
        pdf = os.path.join(out_abs, os.path.splitext(os.path.basename(deck))[0] + ".pdf")
        if rc == 0 and os.path.isfile(pdf):
            return pdf, "pdf via PowerPoint COM"
        return None, "PowerPoint COM export failed rc=%s: %s" % (rc, (se or so)[:200])
    except Exception as exc:
        return None, "PowerPoint COM error: " + str(exc)


def render_deck(deck, out_dir, dpi=110, backend="auto", timeout=300):
    rep = {"status": "unavailable", "deck": os.path.abspath(deck),
           "out_dir": os.path.abspath(out_dir), "backend": None, "pdf": None,
           "pngs": [], "notes": [], "commands": [], "started_at": None}
    os.makedirs(out_dir, exist_ok=True)
    if not os.path.isfile(deck):
        rep["notes"].append("deck_not_found: " + deck)
        return rep
    pdf = None
    soffice = find_soffice() if backend in ("auto", "soffice") else None
    if soffice:
        rep["commands"].append("soffice --headless --convert-to pdf")
        rc, so, se = _run([soffice, "--headless", "--norestore", "--convert-to", "pdf",
                           "--outdir", out_dir, os.path.abspath(deck)], timeout)
        cand = os.path.join(out_dir, os.path.splitext(os.path.basename(deck))[0] + ".pdf")
        if rc == 0 and os.path.isfile(cand):
            pdf = cand
            rep["backend"] = "soffice"
            rep["notes"].append("pdf via LibreOffice: rc=0")
        else:
            rep["notes"].append("soffice failed rc=%s: %s" % (rc, (se or so)[:300]))
    else:
        rep["notes"].append("soffice not found on PATH or standard locations")
    if pdf is None and backend in ("auto", "powerpoint") and find_powerpoint():
        pdf, note = _powerpoint_to_pdf(deck, out_dir, timeout)
        rep["notes"].append(note)
        if pdf:
            rep["backend"] = "powerpoint"
    if pdf:
        rep["pdf"] = os.path.abspath(pdf)
        pngs, notes = pdf_to_png(pdf, out_dir, dpi=dpi)
        rep["pngs"] = [os.path.abspath(p) for p in pngs]
        rep["notes"].extend(notes)
        rep["status"] = "ok" if pngs else "pdf_only"
    else:
        rep["status"] = "unavailable"
        rep["notes"].append(
            "No renderer available (LibreOffice/PowerPoint). pptx structure was still checked by "
            "inspect/audit; do NOT claim visual verification. Install LibreOffice or render "
            "manually, and record the limitation in result.json uncertainty/status.")
    return rep


# ---------------------------------------------------------------- CLI

def _ensure_parent(p):
    if p:
        d = os.path.dirname(os.path.abspath(p))
        if d:
            os.makedirs(d, exist_ok=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strict", action="store_true",
                    help="exit 2 on structural error (default always exits 0 after writing JSON)")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("inspect", help="deck structure / placeholders / inventory")
    p.add_argument("--deck", required=True)
    p.add_argument("--out", default=None, help="output prefix (writes .json and .md)")

    p = sub.add_parser("audit", help="layout/overflow/font/locator/number checks")
    p.add_argument("--deck", required=True)
    p.add_argument("--slides", default=None, help="per-slide evidence mapping JSON")
    p.add_argument("--source", default=None, help="extracted source paper text file")
    p.add_argument("--max-slides", type=int, default=None)
    p.add_argument("--min-body-pt", type=float, default=12.0)
    p.add_argument("--out", default=None)

    p = sub.add_parser("render", help="pptx -> pdf -> png")
    p.add_argument("--deck", required=True)
    p.add_argument("--out-dir", default=None)
    p.add_argument("--dpi", type=int, default=110)
    p.add_argument("--backend", choices=["auto", "soffice", "powerpoint"], default="auto")
    p.add_argument("--timeout", type=int, default=300)

    p = sub.add_parser("diff", help="per-slide diff between two deck versions")
    p.add_argument("--old", required=True)
    p.add_argument("--new", required=True)
    p.add_argument("--out", default=None)

    p = sub.add_parser("text", help="dump slide text + notes")
    p.add_argument("--deck", required=True)
    p.add_argument("--out", default=None)

    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 0
    code = 0
    try:
        if args.cmd == "inspect":
            rep = inspect_deck(args.deck)
            out = args.out or os.path.join("work", "deck_inspect")
            write_json(out + ".json", rep)
            write_text(out + ".md", inspect_markdown(rep))
            print("inspect status=%s slides=%s -> %s.json/.md" % (
                rep.get("status"), rep.get("slide_count"), out))
            if args.strict and rep.get("status") != "ok":
                code = 2
        elif args.cmd == "audit":
            src = None
            if args.source:
                with open(args.source, encoding="utf-8", errors="replace") as fh:
                    src = fh.read()
            rep = audit_deck(args.deck, args.slides, src, args.max_slides, args.min_body_pt)
            out = args.out or os.path.join("work", "deck_audit")
            write_json(out + ".json", rep)
            write_text(out + ".md", audit_markdown(rep))
            print("audit status=%s errors=%d warnings=%d -> %s.json/.md" % (
                rep.get("status"), rep["counts"]["error"], rep["counts"]["warning"], out))
            if args.strict and rep["counts"]["error"]:
                code = 2
        elif args.cmd == "render":
            outdir = args.out_dir or os.path.join("work", "rendered")
            rep = render_deck(args.deck, outdir, args.dpi, args.backend, args.timeout)
            write_json(os.path.join(outdir, "render_report.json"), rep)
            print("render status=%s backend=%s pdf=%s pngs=%d" % (
                rep["status"], rep["backend"], rep["pdf"], len(rep["pngs"])))
            for n in rep["notes"]:
                print("  note:", n)
        elif args.cmd == "diff":
            rep = diff_decks(args.old, args.new)
            out = args.out or os.path.join("work", "deck_diff")
            write_json(out + ".json", rep)
            write_text(out + ".md", diff_markdown(rep))
            print("diff status=%s summary=%s -> %s.json/.md" % (
                rep.get("status"), json.dumps(rep.get("summary", {})), out))
        elif args.cmd == "text":
            rep = deck_text(args.deck)
            out = args.out or os.path.join("work", "deck_text.json")
            write_json(out, rep)
            print("text status=%s slides=%d -> %s" % (
                rep.get("status"), len(rep.get("slides", [])), out))
    except Exception as exc:
        eprint("deck_tools error (non-fatal): %r" % (exc,))
        try:
            out = getattr(args, "out", None) or os.path.join(
                "work", "deck_%s" % args.cmd)
            if args.cmd == "render":
                out = os.path.join(args.out_dir or os.path.join("work", "rendered"),
                                   "render_report")
            write_json(out + ".json", {"status": "error", "error": repr(exc)})
        except Exception:
            pass
        code = 0
    return code


if __name__ == "__main__":
    sys.exit(main())
