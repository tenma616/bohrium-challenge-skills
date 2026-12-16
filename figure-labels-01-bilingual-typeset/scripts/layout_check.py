#!/usr/bin/env python3
"""layout_check.py — measurement-based label layout check.

Input: a label_plan.json (authored by the agent from the real case) whose labels have
`position` = {x, y, w, h} in figure pixel coordinates, `replacement` (per language) or
`bilingual`, and optional `font_size_pt`, `max_width`, `canvas` = [W, H] at plan level
(`figure_size_px`).

For each label and each language text:
  - estimate text width: PIL default font metrics if Pillow is importable, else a
    documented heuristic (0.55 * font_size_px for Latin, 1.0 * font_size_px for CJK
    characters; note which method was used in the report);
  - wrap at `max_width` (default: box width) on word boundaries for Latin and
    character/semantic boundaries for CJK (never split numbers from their unit);
  - check overflow: needed height > box height, or a single unbreakable token wider
    than the box;
  - check overlap between label boxes (and against canvas bounds).

Writes a layout_report.json with per-label findings, overall `ok` and all findings;
prints a summary. Third-party optional: Pillow. Always exits 0 unless arguments invalid.
"""
import argparse
import json
import os
import re
import sys

LATIN_UNIT_RE = re.compile(r"^\d+(?:\.\d+)?\s?[A-Za-zµμ%°°C/]+$")
CJK_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")


def load(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def char_px(ch, font_size_px, width_fn):
    if width_fn:
        try:
            return width_fn(ch)
        except Exception:
            pass
    if CJK_RE.match(ch) or ord(ch) > 0x2E80:
        return font_size_px * 1.0
    if ch == " ":
        return font_size_px * 0.28
    if ch in "ilI.,:;'|!()[]":
        return font_size_px * 0.30
    if ch in "mwMW":
        return font_size_px * 0.85
    return font_size_px * 0.55


def measure(text, font_size_px, width_fn=None):
    return sum(char_px(c, font_size_px, width_fn) for c in text)


def tokenize(text):
    """Return tokens: CJK chars individually, Latin words + trailing spaces."""
    tokens = []
    cur = ""
    for ch in text:
        if CJK_RE.match(ch) or ord(ch) > 0x2E80:
            if cur:
                tokens.append(cur)
                cur = ""
            tokens.append(ch)
        elif ch == " ":
            if cur:
                tokens.append(cur + " ")
                cur = ""
            elif tokens and tokens[-1].endswith(" "):
                tokens[-1] += " "
            elif tokens:
                tokens[-1] += " "
            else:
                tokens.append(" ")
        else:
            cur += ch
    if cur:
        tokens.append(cur)
    # merge a number token with its following unit token so they never wrap apart
    merged = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if re.fullmatch(r"\d+(?:\.\d+)?\s?", t) and i + 1 < len(tokens) and \
                re.match(r"^[A-Za-zµμ%°]+", tokens[i + 1].strip()):
            merged.append(t + tokens[i + 1])
            i += 2
        elif LATIN_UNIT_RE.match(t) and i + 1 < len(tokens) and \
                re.match(r"^[A-Za-zµμ%°]+", tokens[i + 1].strip()):
            merged.append(t + tokens[i + 1])
            i += 2
        else:
            merged.append(t)
            i += 1
    return merged


def wrap(text, max_width, font_size_px, width_fn=None):
    """Greedy wrap; returns (lines, overflow_reason_or_None)."""
    tokens = tokenize(text)
    lines, cur = [], ""
    too_wide = []
    for t in tokens:
        cand = cur + t
        w = measure(cand, font_size_px, width_fn)
        if w <= max_width or not cur:
            cur = cand
            if not cur.strip():
                cur = ""
        else:
            lines.append(cur.rstrip())
            cur = t.lstrip()
        if measure(t.strip(), font_size_px, width_fn) > max_width and t.strip():
            too_wide.append(t.strip())
    if cur.strip():
        lines.append(cur.rstrip())
    if not lines:
        lines = [""]
    overflow = None
    if too_wide:
        overflow = f"unbreakable token wider than max_width: {too_wide[0]!r}"
    return lines, overflow


def make_pil_width_fn(font_size_px):
    try:
        from PIL import ImageFont
    except Exception:
        return None, None
    try:
        font = ImageFont.load_default()
        cache = {}

        def wf(s):
            v = cache.get(s)
            if v is None:
                try:
                    bbox = font.getbbox(s)
                    v = max(bbox[2] - bbox[0], 0.0) * (font_size_px / 10.0)
                except Exception:
                    v = len(s) * font_size_px * 0.55
                cache[s] = v
            return v
        return wf, "PIL default font scaled by font_size/10 (approximate; verify visually)"
    except Exception:
        return None, None


def intersects(a, b):
    return not (a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"] or
                a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--line-height-ratio", type=float, default=1.15)
    a = ap.parse_args()
    plan = load(a.plan)
    fonts = plan.get("fonts") or {}
    default_pt = fonts.get("default_pt", 9)
    min_pt = fonts.get("min_pt", 4)
    ratio = fonts.get("line_height_ratio", a.line_height_ratio) or a.line_height_ratio
    canvas = plan.get("figure_size_px")
    report = {"plan": a.plan, "ok": True, "method": None, "findings": [],
              "labels": [], "overlaps": [], "canvas": canvas}

    for lab in plan.get("labels") or []:
        lid = lab.get("label_id")
        pos = lab.get("position") or {}
        if not isinstance(pos, dict) or not all(k in pos for k in ("x", "y", "w", "h")):
            report["labels"].append({"label_id": lid, "checked": False,
                                     "reason": "no pixel position box (x,y,w,h)"})
            continue
        fs_pt = lab.get("font_size_pt", default_pt)
        fs_px = float(fs_pt) * 96.0 / 72.0
        wf, method = make_pil_width_fn(fs_px)
        if wf is None:
            method = "heuristic: 0.55*px Latin glyph avg, 1.0*px CJK, 0.28*px space"
        report["method"] = method
        texts = {}
        rep = lab.get("replacement") or {}
        for lang, t in rep.items():
            if t:
                texts[lang] = t
        for lang, t in (lab.get("bilingual") or {}).items():
            if t:
                texts["bilingual:" + lang] = t
        if not texts and lab.get("original_text"):
            texts["original"] = lab["original_text"]
        entry = {"label_id": lid, "checked": True, "font_size_pt": fs_pt,
                 "font_size_px": round(fs_px, 2), "box": pos, "texts": []}
        for lang, t in texts.items():
            max_w = lab.get("max_width") or pos["w"]
            lines, overflow = wrap(str(t), float(max_w), fs_px, wf)
            max_line_w = max((measure(l, fs_px, wf) for l in lines), default=0)
            need_h = len(lines) * fs_px * ratio
            fits_h = need_h <= float(pos["h"]) + 1e-6
            fits_w = max_line_w <= float(max_w) + 1e-6
            ok = fits_h and fits_w and overflow is None
            te = {"language": lang, "text": t, "lines": lines,
                  "line_count": len(lines), "max_line_width_px": round(max_line_w, 1),
                  "needed_height_px": round(need_h, 1), "box_width": pos["w"],
                  "box_height": pos["h"], "fits_width": fits_w, "fits_height": fits_h,
                  "overflow": overflow, "ok": ok}
            if not ok:
                report["ok"] = False
                report["findings"].append(
                    f"{lid}/{lang}: layout overflow (fits_width={fits_w}, "
                    f"fits_height={fits_h}, lines={len(lines)}, "
                    f"needed_h={round(need_h,1)} > box_h={pos['h']}), overflow={overflow}")
            if fs_pt < min_pt:
                te["below_min_pt"] = True
                report["findings"].append(
                    f"{lid}/{lang}: font size {fs_pt}pt below min_pt {min_pt}")
                report["ok"] = False
            entry["texts"].append(te)
        if canvas and isinstance(canvas, list) and len(canvas) == 2:
            if pos["x"] < 0 or pos["y"] < 0 or pos["x"] + pos["w"] > canvas[0] or \
                    pos["y"] + pos["h"] > canvas[1]:
                report["ok"] = False
                report["findings"].append(
                    f"{lid}: box {pos} outside canvas {canvas}")
        report["labels"].append(entry)

    boxes = [(lab.get("label_id"), lab.get("position")) for lab in plan.get("labels") or []
             if isinstance(lab.get("position"), dict) and
             all(k in (lab.get("position") or {}) for k in ("x", "y", "w", "h"))]
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            id1, b1 = boxes[i]
            id2, b2 = boxes[j]
            if intersects(b1, b2):
                report["overlaps"].append({"a": id1, "b": id2})
                report["findings"].append(f"label boxes overlap: {id1} vs {id2}")
                report["ok"] = False

    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.plan)),
                                "layout_report.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({"out": out, "ok": report["ok"],
                      "labels_checked": sum(1 for l in report["labels"] if l.get("checked")),
                      "findings": report["findings"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
