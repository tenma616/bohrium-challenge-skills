"""Paragraph reconstruction: turn ordered layout blocks into translation units.

A unit is the smallest thing that gets translated and verified. It keeps the
block ids it came from, so every translated paragraph can point back to a page
and a block, and a paragraph that continues across a page break is merged into
one unit with two anchors instead of being translated twice.
"""

import re

from docmodel import normalise, sha256_text

TERMINAL = ".!?。！？…:：;；"
LIST_START = re.compile(r"^\s*(?:[-*•·]|\(?\d+[.)]|\[?\d+\]|第?[一二三四五六七八九十]+[、.)])\s+")
BULLET_ONLY = re.compile(r"^\s*(?:[-*•·–—]+)\s*$")
CJK = re.compile(r"[\u3400-\u9fff]")

ROLE_ORDER = (
    "heading", "abstract", "body", "caption", "table_cell", "footnote", "reference",
)


def _sentence_end(text):
    body = text.rstrip()
    if not body:
        return True
    tail = body[-1]
    if tail in TERMINAL:
        return True
    # a line ending in a closing quote or bracket after a full stop still ends
    if tail in "\"'”’)]）】" and len(body) > 1 and body[-2] in TERMINAL:
        return True
    return False


def _hyphen_break(text):
    body = text.rstrip()
    return len(body) > 1 and body[-1] == "-" and body[-2].isalpha()


def _starts_lower(text):
    body = text.lstrip()
    if not body:
        return False
    return body[0].islower() or CJK.match(body[0]) is not None


def _is_list_item(text):
    return bool(LIST_START.match(text))


def _norm_dup(text):
    return re.sub(r"\s+", " ", normalise(text)).strip().lower()


def token_estimate(text):
    """Rough token count: CJK chars count ~1, latin words ~1.3."""
    cjk = len(CJK.findall(text))
    latin = len(re.findall(r"[A-Za-z0-9]+(?:[.'-][A-Za-z0-9]+)*", text))
    other = max(0, len(text) - cjk) // 12
    return max(1, int(cjk * 1.0 + latin * 1.3 + other))


def section_path_map(doc_info):
    mapping = {}
    for sec in (doc_info.get("structure") or {}).get("sections", []) or []:
        path = sec.get("path") or []
        for bid in sec.get("block_ids", []) or []:
            mapping[bid] = path
    return mapping


def ordered_blocks(doc_info):
    """(page, block) in page order, then reading order inside the page."""
    for page in doc_info.get("pages", []) or []:
        for block in sorted(page.get("blocks", []) or [],
                            key=lambda b: (b.get("order", 0), b.get("reading_index", 0))):
            yield page, block


def _continue_block(prev_block, prev_page_no, block, page_no):
    if prev_block is None:
        return False
    if block.get("role") not in ("body", "abstract"):
        return False
    if prev_block.get("role") not in ("body", "abstract"):
        return False
    if page_no != prev_page_no and page_no != prev_page_no + 1:
        return False
    prev_text = prev_block.get("text", "")
    text = block.get("text", "")
    if not prev_text or not text:
        return False
    if _sentence_end(prev_text):
        return False
    if _is_list_item(text):
        return False
    if block.get("level"):
        return False
    prev_col = prev_block.get("column", -1)
    col = block.get("column", -1)
    if prev_col >= 0 and col >= 0 and prev_col != col:
        return False
    return _starts_lower(text)


def _join(prev_text, text):
    if _hyphen_break(prev_text):
        return prev_text.rstrip()[:-1] + text.lstrip()
    return prev_text.rstrip() + " " + text.lstrip()


def build_units(doc_info):
    paths = section_path_map(doc_info)
    units = []
    seen = {}
    current = None
    prev_block = None
    prev_page_no = None

    for page, block in ordered_blocks(doc_info):
        role = block.get("role") or "body"
        if role == "furniture":
            continue
        text = (block.get("text") or "").strip()
        if not text or BULLET_ONLY.match(text):
            continue
        page_no = block.get("page") or page.get("page") or 1

        if _continue_block(prev_block, prev_page_no, block, page_no):
            current["text"] = _join(current["text"], text)
            current["spans"].append(block.get("block_id"))
            current["anchors"].append({"page": page_no, "block_id": block.get("block_id")})
            x0, y0, x1, y1 = current["bbox"]
            bx0, by0, bx1, by1 = block.get("bbox") or [0, 0, 0, 0]
            current["bbox"] = [min(x0, bx0), min(y0, by0), max(x1, bx1), max(y1, by1)]
            current["pages"] = sorted(set(current["pages"] + [page_no]))
            prev_block = block
            prev_page_no = page_no
            continue

        unit = {
            "unit_id": "u%04d" % (len(units) + 1),
            "role": role,
            "page": page_no,
            "pages": [page_no],
            "spans": [block.get("block_id")],
            "anchors": [{"page": page_no, "block_id": block.get("block_id")}],
            "bbox": list(block.get("bbox") or [0, 0, 0, 0]),
            "column": block.get("column", -1),
            "section": list(paths.get(block.get("block_id"), []) or []),
            "level": block.get("level"),
            "text": text,
            "status": "pending",
        }
        key = _norm_dup(text)
        if key and len(key) >= 40:
            if key in seen:
                unit["duplicates_of"] = seen[key]
            else:
                seen[key] = unit["unit_id"]
        units.append(unit)
        current = unit
        prev_block = block
        prev_page_no = page_no

    for unit in units:
        unit["token_estimate"] = token_estimate(unit["text"])
        unit["text_sha256"] = sha256_text(unit["text"])

    stats = {
        "units": len(units),
        "by_role": {},
        "pages": len(doc_info.get("pages", []) or []),
        "duplicates": sum(1 for u in units if u.get("duplicates_of")),
        "tokens": sum(u["token_estimate"] for u in units),
        "merged_across_pages": sum(1 for u in units if len(u["pages"]) > 1),
    }
    for unit in units:
        stats["by_role"][unit["role"]] = stats["by_role"].get(unit["role"], 0) + 1

    return {"units": units, "stats": stats, "meta": doc_info.get("meta") or {},
            "structure": doc_info.get("structure") or {}, "path": doc_info.get("path"),
            "pages": doc_info.get("pages", []) or []}


def unit_index(units):
    return {u["unit_id"]: u for u in units}
