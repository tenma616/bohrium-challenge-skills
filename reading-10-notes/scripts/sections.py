"""Turn a laid-out document into model-sized section units.

The notebook skill must keep the paper's own skeleton.  So sections come from the
detected heading tree first; a synthetic split is only used when a document has no
usable headings at all (scans, badly tagged PDFs) and is marked as such.

Output shape::

    {"sections": [{"section_id": "s01", "path": [...], "level": 1, "title": "...",
                   "page_from": 1, "page_to": 2, "block_ids": [...],
                   "tokens": 240, "text": "...",
                   "chunks": [{"chunk_id": "s01c1", "text": "...", "tokens": 240,
                               "block_ids": [...]}]}],
     "stats": {"sections": 8, "chunks": 10, "synthetic": False, "tokens": 2100}}
"""

from __future__ import annotations

import re

try:  # support both "python -m scripts.cli" and flat sys.path imports
    from segment import token_estimate
except ImportError:  # pragma: no cover
    from .segment import token_estimate

MAX_SECTION_TOKENS = 1600
MIN_SECTION_TOKENS = 80
MAX_SECTIONS = 40
SYNTHETIC_TARGET = 1200

_HEADING_LIKE = re.compile(r"^\s*(?:\d+(?:\.\d+)*\.?\s+|chapter\s+\d+|第[一二三四五六七八九十]+[章节]|"
                           r"abstract|introduction|related work|background|methods?|materials|results?|"
                           r"discussion|conclusions?|limitations?|references|acknowledge?ments?)\b",
                           re.IGNORECASE)
_USABLE_TEXT_ROLES = ("body", "abstract", "caption", "table_cell", "footnote", "heading")


def _block_index(doc_info):
    index = {}
    for page in doc_info.get("pages", []) or []:
        page_no = page.get("page") or page.get("page_no") or 1
        for block in page.get("blocks", []) or []:
            bid = block.get("block_id")
            if bid:
                index[bid] = (page_no, block)
    return index


def _ordered_ids(doc_info):
    """Block ids in reading order (page, then in-page order)."""
    out = []
    for page in doc_info.get("pages", []) or []:
        for block in sorted(page.get("blocks", []) or [],
                            key=lambda b: (b.get("order", 0), b.get("reading_index", 0))):
            if block.get("block_id"):
                out.append(block["block_id"])
    return out


def flatten_sections(structure):
    """Depth-first walk of the heading tree, in document order."""
    flat = []

    def walk(nodes):
        for node in nodes or []:
            flat.append(node)
            walk(node.get("children") or [])

    walk((structure or {}).get("sections") or [])
    return flat


def _node_text(node, index):
    parts = []
    for bid in node.get("block_ids") or []:
        hit = index.get(bid)
        if not hit:
            continue
        _, block = hit
        role = block.get("role") or "body"
        text = (block.get("text") or "").strip()
        if not text or role not in _USABLE_TEXT_ROLES:
            continue
        parts.append(text)
    return parts


def _chunk_block(bid, page_no, text):
    return "[p%d %s] %s" % (page_no, bid, text)


def _split_long(text_parts, max_tokens):
    """Greedy paragraph packing, never splitting a paragraph unless it alone is huge."""
    chunks, current, current_tokens = [], [], 0
    for part in text_parts:
        tokens = token_estimate(part["text"])
        if current and current_tokens + tokens > max_tokens:
            chunks.append(current)
            current, current_tokens = [], 0
        if tokens > max_tokens:
            # split an oversized paragraph on sentence boundaries
            pieces, buf = [], ""
            for sentence in re.split(r"(?<=[.!?。！？])\s+", part["text"]):
                if buf and token_estimate(buf + " " + sentence) > max_tokens:
                    pieces.append(buf)
                    buf = sentence
                else:
                    buf = (buf + " " + sentence).strip() if buf else sentence
            if buf:
                pieces.append(buf)
            for piece in pieces:
                chunks.append([{"block_id": part["block_id"], "page": part["page"], "text": piece}])
            continue
        current.append(part)
        current_tokens += tokens
    if current:
        chunks.append(current)
    return chunks


def _normalise_levels(sections):
    """Map the raw heading levels onto 1..3 by rank.

    Layout assigns levels from a font-size ratio, so a paper whose headings are
    all one size can end up with every section at level 3 (or all at 1).  What
    the notes care about is relative depth: rank the levels that actually occur
    and compress them into 1, 2, 3.  Front matter keeps level 0.
    """
    levels = sorted({int(s.get("level") or 1) for s in sections if int(s.get("level") or 0) > 0})
    if not levels:
        return sections
    rank = {lvl: min(idx + 1, 3) for idx, lvl in enumerate(levels)}
    for sec in sections:
        lvl = int(sec.get("level") or 0)
        if lvl > 0:
            sec["level"] = rank.get(lvl, min(len(levels), 3))
            sec["raw_level"] = lvl
    return sections


def _heading_nodes(index, ordered):
    """Sections straight from heading blocks, for readers without a structure tree."""
    nodes = []
    current = None
    for bid in ordered:
        page, block = index[bid]
        role = block.get("role") or "body"
        text = (block.get("text") or "").strip()
        if role == "heading" and text:
            current = {"text": text, "level": int(block.get("level") or 1),
                       "block_id": bid, "block_ids": [bid], "page": page}
            nodes.append(current)
        elif current is not None and role in ("body", "abstract", "caption", "reference",
                                              "footnote", "table_cell"):
            current["block_ids"].append(bid)
    stack = []
    for node in nodes:
        level = max(1, node["level"])
        stack = [s for s in stack if s["level"] < level][:level - 1]
        node["path"] = [s["text"] for s in stack] + [node["text"]]
        stack.append(node)
    return nodes


def build_sections(doc_info, max_section_tokens=MAX_SECTION_TOKENS,
                   min_section_tokens=MIN_SECTION_TOKENS, max_sections=MAX_SECTIONS):
    index = _block_index(doc_info)
    ordered = _ordered_ids(doc_info)
    order_pos = {bid: pos for pos, bid in enumerate(ordered)}
    flat = flatten_sections(doc_info.get("structure") or {})
    if not flat:
        flat = _heading_nodes(index, ordered)
    sections = []
    synthetic = False

    for node in flat:
        parts = _node_text(node, index)
        if not parts:
            continue
        bids = [bid for bid in (node.get("block_ids") or []) if bid in index]
        pages = [index[bid][0] for bid in bids] or [node.get("page") or 1]
        sections.append({
            "title": (node.get("text") or "").strip(),
            "path": list(node.get("path") or [node.get("text") or ""]),
            "level": int(node.get("level") or 1),
            "heading_block_id": node.get("block_id"),
            "block_ids": bids,
            "page_from": min(pages),
            "page_to": max(pages),
            "text_parts": parts,
            "tokens": sum(token_estimate(t) for t in parts),
            "synthetic": False,
        })

    # front matter: text before the first heading (title page, abstract without heading)
    first_pos = min((order_pos.get(b, 10 ** 9) for b in (sections[0]["block_ids"] if sections else [])
                     if b in order_pos), default=10 ** 9)
    front_ids = []
    for bid in ordered:
        if order_pos.get(bid, 10 ** 9) >= first_pos:
            break
        page_no, block = index[bid]
        if (block.get("role") or "body") in ("body", "abstract"):
            front_ids.append(bid)
    if front_ids:
        parts = [(index[b][1].get("text") or "").strip() for b in front_ids]
        parts = [t for t in parts if t]
        if parts:
            pages = [index[b][0] for b in front_ids]
            sections.insert(0, {
                "title": "Front matter", "path": ["Front matter"], "level": 0,
                "heading_block_id": None, "block_ids": front_ids,
                "page_from": min(pages), "page_to": max(pages), "text_parts": parts,
                "tokens": sum(token_estimate(t) for t in parts), "synthetic": False,
            })

    if not sections:
        synthetic = True
        sections = _synthetic_sections(index, ordered)

    sections = _normalise_levels(sections)
    sections = _merge_micro(sections, min_section_tokens)
    sections = _cap(sections, max_sections)

    out = []
    total_chunks = 0
    for n, sec in enumerate(sections, start=1):
        sec_id = "s%02d" % n
        chunks = _split_long(
            [{"block_id": p["block_id"], "page": p["page"], "text": p["text"]}
             for p in ({"block_id": bid, "page": index[bid][0],
                        "text": (index[bid][1].get("text") or "").strip()} for bid in sec["block_ids"])],
            max_section_tokens)
        chunk_records = []
        for c_n, chunk in enumerate(chunks, start=1):
            text = "\n\n".join(_chunk_block(p["block_id"], p["page"], p["text"]) for p in chunk)
            chunk_records.append({
                "chunk_id": "%sc%d" % (sec_id, c_n),
                "text": text,
                "tokens": sum(token_estimate(p["text"]) for p in chunk),
                "block_ids": [p["block_id"] for p in chunk],
            })
        total_chunks += len(chunk_records)
        out.append({
            "section_id": sec_id,
            "path": sec["path"],
            "title": sec["title"],
            "level": sec["level"],
            "heading_block_id": sec.get("heading_block_id"),
            "block_ids": sec["block_ids"],
            "page_from": sec["page_from"],
            "page_to": sec["page_to"],
            "tokens": sec["tokens"],
            "synthetic": sec["synthetic"],
            "chunks": chunk_records,
        })

    stats = {"sections": len(out), "chunks": total_chunks, "synthetic": synthetic,
             "tokens": sum(s["tokens"] for s in out)}
    return {"sections": out, "stats": stats}


def _synthetic_sections(index, ordered):
    """Fallback: pack blocks into pseudo sections of roughly SYNTHETIC_TARGET tokens."""
    sections, current, tokens, pages = [], [], 0, []

    def flush():
        if not current:
            return
        sections.append({
            "title": "Part %d" % (len(sections) + 1),
            "path": ["Part %d" % (len(sections) + 1)],
            "level": 1, "heading_block_id": None, "block_ids": list(current),
            "page_from": min(pages), "page_to": max(pages),
            "text_parts": [(index[b][1].get("text") or "").strip() for b in current],
            "tokens": tokens, "synthetic": True,
        })

    for bid in ordered:
        page_no, block = index[bid]
        if (block.get("role") or "body") not in ("body", "abstract"):
            continue
        text = (block.get("text") or "").strip()
        if not text:
            continue
        cost = token_estimate(text)
        if current and tokens + cost > SYNTHETIC_TARGET:
            flush()
            current, tokens, pages = [], 0, []
        current.append(bid)
        tokens += cost
        pages.append(page_no)
    flush()
    return sections


def _merge_micro(sections, min_tokens):
    """Fold tiny sections into their parent so the prompt budget is not wasted."""
    if not sections:
        return sections
    out = []
    for sec in sections:
        keep_alone = bool(re.match(r"^\s*(\d+\.?\s*)?(references|bibliography|appendix|supplementary)",
                                   (sec.get("title") or ""), re.I))
        if out and not keep_alone and sec["tokens"] < min_tokens and sec["path"] and out[-1]["path"] \
                and sec["path"][:-1] == out[-1]["path"][:-1]:
            parent = out[-1]
            parent["text_parts"].extend(sec["text_parts"])
            parent["block_ids"].extend(sec["block_ids"])
            parent["tokens"] += sec["tokens"]
            parent["page_to"] = max(parent["page_to"], sec["page_to"])
            parent.setdefault("merged_titles", []).append(sec["title"])
            continue
        out.append(sec)
    return out


def _cap(sections, max_sections):
    """Keep the highest-level sections when a document has an absurd heading count."""
    if len(sections) <= max_sections:
        return sections
    keep = [s for s in sections if s["level"] <= 1]
    if len(keep) >= max_sections:
        return keep[:max_sections]
    seen = {id(s) for s in keep}
    for sec in sections:
        if len(keep) >= max_sections:
            break
        if id(sec) not in seen:
            keep.append(sec)
    return keep


def section_text(section):
    return "\n\n".join(" ".join(part.split()) for part in section.get("text_parts") or [])
