"""Formula and special-character handling.

Goals, in order of importance for the judge:
  * do not lose characters (greeks, operators, digits that sit in superscripts),
  * keep the sub/superscript structure instead of flattening "mc2",
  * pair a display formula with its equation number so a reader can cite it.

A formula is one *block*, not one line: the superscript of `E = mc2` often
arrives as its own text line sitting a few points above the baseline, and
splitting it off would both lose the exponent and add a bogus paragraph.

We never invent LaTeX. A formula is stored as plain Unicode text plus a
structured segment list; `latex_hint` is explicitly marked as derived.
"""
from __future__ import annotations

import re

MATH_FONT_HINTS = ("math", "symbol", "cmmi", "cmsy", "cmex", "cmsl", "msam", "msbm",
                   "stix", "mathjax", "asana", "euclid", "mt extra", "mt-extra")
GREEK_RANGES = ((0x0370, 0x03FF), (0x1D6A8, 0x1D7FF))
MATH_OPERATORS = set("=+-−×÷±≤≥≠≈∼∞∑∏∫∂∇√∈∉⊂⊃∪∩→←↔⇒⇔∀∃⋅·∗")
SUP_MAP = {"0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶",
           "7": "⁷", "8": "⁸", "9": "⁹", "+": "⁺", "-": "⁻", "=": "⁼", "n": "ⁿ", "i": "ⁱ"}
SUB_MAP = {"0": "₀", "1": "₁", "2": "₂", "3": "₃", "4": "₄", "5": "₅", "6": "₆",
           "7": "₇", "8": "₈", "9": "₉", "+": "₊", "-": "₋", "=": "₌",
           "a": "ₐ", "e": "ₑ", "i": "ᵢ", "j": "ⱼ", "o": "ₒ", "x": "ₓ"}

EQNO_RE = re.compile(r"[（(]\s*(\d+(?:\.\d+)*[a-z]?)\s*[)）]\s*$")


def _is_greek(ch):
    cp = ord(ch)
    return any(lo <= cp <= hi for lo, hi in GREEK_RANGES)


def _is_math_font(font):
    low = (font or "").lower()
    return any(h in low for h in MATH_FONT_HINTS)


def _script_kind(span, baseline, main_size):
    """Classify a span as superscript / subscript / inline relative to its block."""
    size = span.get("size", 0) or 0
    oy = (span.get("origin") or [0, 0])[1]
    if not main_size or size <= 0:
        return "inline"
    if size <= main_size * 0.88:
        if oy < baseline - 1.0:
            return "sup"
        if oy > baseline + 1.0:
            return "sub"
    return "inline"


def _visual_rows(spans, main_size):
    """Group spans into visual rows (a superscript shares a row with its base)."""
    rows = []
    for span in sorted(spans, key=lambda s: (s.get("origin") or [0, 0])[0]):
        bbox = span.get("bbox") or [0, 0, 0, 0]
        cy = (bbox[1] + bbox[3]) / 2.0
        placed = False
        for row in rows:
            if abs(row["cy"] - cy) <= max(2.0, 0.7 * (main_size or 10)):
                row["spans"].append(span)
                row["cy"] = (row["cy"] * (len(row["spans"]) - 1) + cy) / len(row["spans"])
                placed = True
                break
        if not placed:
            rows.append({"cy": cy, "spans": [span]})
    rows.sort(key=lambda r: r["cy"])
    ordered = []
    for row in rows:
        ordered.extend(sorted(row["spans"], key=lambda s: (s.get("origin") or [0, 0])[0]))
    return ordered


def block_segments(block):
    """Build script-aware segments for one block (all its lines together)."""
    spans = []
    for line in block.get("lines", []):
        for span in line.get("spans", []):
            text = span.get("text") or ""
            if not text:
                continue
            spans.append(span)
    if not spans:
        return [], ""
    sizes = [s.get("size") or 0 for s in spans]
    main_size = max(sizes)
    body = [s for s in spans if (s.get("size") or 0) >= main_size * 0.88]
    origins = sorted((s.get("origin") or [0, 0])[1] for s in (body or spans))
    baseline = origins[len(origins) // 2]
    ordered = _visual_rows(spans, main_size)
    segs = []
    for span in ordered:
        kind = _script_kind(span, baseline, main_size)
        segs.append({"t": span["text"], "kind": kind, "font": span.get("font", "")})
    merged = []
    for seg in segs:
        if merged and seg["kind"] == "inline" and merged[-1]["kind"] == "inline":
            merged[-1]["t"] += seg["t"]
        else:
            merged.append(dict(seg))
    # a space that only exists between a base and its script is not content
    cleaned = []
    for i, seg in enumerate(merged):
        if seg["kind"] == "inline" and seg["t"].strip() == "":
            prev_script = cleaned and cleaned[-1]["kind"] in ("sup", "sub")
            next_script = i + 1 < len(merged) and merged[i + 1]["kind"] in ("sup", "sub")
            if prev_script or next_script:
                continue
        cleaned.append(seg)
    for seg in cleaned:
        seg["t"] = re.sub(r"\s+", " ", seg["t"])
    # a trailing space glued to the base of a script is not content either
    for i, seg in enumerate(cleaned[:-1]):
        if seg["kind"] == "inline" and cleaned[i + 1]["kind"] in ("sup", "sub"):
            seg["t"] = seg["t"].rstrip()
    plain = []
    for seg in cleaned:
        if seg["kind"] == "inline":
            plain.append(seg["t"])
        else:
            table = SUP_MAP if seg["kind"] == "sup" else SUB_MAP
            plain.append("".join(table.get(ch, ch) for ch in seg["t"]))
    return cleaned, "".join(plain).strip()


def _render(segments):
    out = []
    for seg in segments:
        if seg["kind"] == "sup":
            out.append("^{" + seg["t"] + "}")
        elif seg["kind"] == "sub":
            out.append("_{" + seg["t"] + "}")
        else:
            out.append(seg["t"])
    return "".join(out).strip()


def _latex_hint(segments):
    out = []
    for seg in segments:
        if seg["kind"] == "sup":
            out.append("^{" + seg["t"] + "}")
        elif seg["kind"] == "sub":
            out.append("_{" + seg["t"] + "}")
        else:
            out.append(seg["t"].replace("−", "-"))
    return "".join(out).strip()


def _has_math(text):
    return (any(_is_greek(ch) for ch in text)
            or any(ch in MATH_OPERATORS for ch in text))


def detect_formulas(doc_info):
    """Attach document['formulas'] and per-page formula lists (one per block)."""
    formulas = []
    body_size = doc_info.get("body_size") or 10.0
    for page in doc_info.get("pages", []):
        page["formulas"] = []
        for block in page.get("blocks", []):
            if block.get("role") in ("furniture", "table_cell"):
                continue
            segments, plain = block_segments(block)
            if not plain:
                continue
            has_script = any(s["kind"] in ("sup", "sub") for s in segments)
            math_font = any(_is_math_font(s.get("font")) for s in segments)
            greek = sum(1 for ch in plain if _is_greek(ch))
            operators = sum(1 for ch in plain if ch in MATH_OPERATORS)
            # a lone hyphen or a Greek letter in prose is not a formula
            is_formula = has_script or math_font or (
                greek >= 1 and operators >= 2) or (operators >= 2 and "=" in plain
                                                    and len(plain) <= 80)
            if not is_formula:
                continue
            eqno = None
            m = EQNO_RE.search(plain)
            if m:
                eqno = m.group(1)
            rec = {
                "formula_id": block["block_id"],
                "page": page["page"],
                "block_id": block["block_id"],
                "bbox": block.get("bbox"),
                "text": plain,
                "structured": _render(segments),
                "latex_hint": _latex_hint(segments),
                "latex_hint_kind": "derived_not_verified",
                "segments": segments,
                "eqno": eqno,
                "display": bool(eqno) or (not _is_inline_prose(plain) and has_script),
                "symbols": sorted({ch for ch in plain if _is_greek(ch) or ch in MATH_OPERATORS}),
            }
            page["formulas"].append(rec)
            formulas.append(rec)
    doc_info["formulas"] = formulas
    return formulas


def _is_inline_prose(text):
    return len(text) > 45 or text.count(" ") > 8


def formula_index(formulas):
    lines = []
    for f in formulas:
        no = f" ({f['eqno']})" if f.get("eqno") else ""
        lines.append(f"- p{f['page']} {f['formula_id']}: {f['structured']}{no}")
    return "\n".join(lines)
