"""Structure a manuscript: blocks, sentences, citation markers, protected spans.

Everything here is deterministic.  Offsets are character offsets into the original
manuscript text so every rewrite can be traced back to the exact place it touched.
"""
from __future__ import annotations

import re
import unicodedata

CJK_RANGE = r"\u3400-\u9fff"

HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(\S.*)$")
LIST_RE = re.compile(r"^\s{0,3}(?:[-*+]|\d+[.)])\s+")
TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
FOOTNOTE_DEF_RE = re.compile(r"^\s*\[\^([\w-]+)\]:\s*(.*)$")
REF_HEADING_RE = re.compile(r"^\s*(?:#{1,6}\s*)?(?:参考文献|references?|bibliography|文献列表|引用文献)\s*$", re.I)

SENT_END = "。！？；!?;"
SENT_SPLIT_RE = re.compile(r"(?<=[" + SENT_END + r"])|(?<=[.](?=\s+[A-Z(\[" + CJK_RANGE + r"]))")
CJK_END_RE = re.compile(r"[。！？；]")

# ---- citation markers -------------------------------------------------------
NUM_MARK_RE = re.compile(r"\[\s*(\d{1,3}(?:\s*[,，\-–—]\s*\d{1,3})*)\s*\]")
NUMBER_LIST_SPLIT_RE = re.compile(r"\s*[,，]\s*|\s*[\-–—]\s*")
SUP_MARK_RE = re.compile(r"(?:\^|<sup>)\s*\[?\s*(\d{1,3}(?:\s*[,，\-–—]\s*\d{1,3})*)\s*\]?\s*(?:</sup>)?")
AUTHOR_DATE_RE = re.compile(
    r"[（(]\s*([A-Z][A-Za-z'’\-]+(?:\s+(?:et\s+al\.?|and|&|与)\s+[A-Za-z'’\-]+)?)"
    r"\s*[,，]?\s*((?:19|20)\d{2}[a-z]?)\s*[)）]"
)
AUTHOR_DATE_CJK_RE = re.compile(r"[（(]\s*([\u3400-\u9fff]{2,4})(?:等)?\s*[,，]\s*((?:19|20)\d{2})[a-z]?\s*[)）]")
CITE_KEY_RE = re.compile(r"[\[{]@([\w:.\-]+)(?:[,，]\s*p{1,2}\.\s*([\w\-]+))?[\]}]")
FOOTNOTE_MARK_RE = re.compile(r"\[\^([\w-]+)\]")

# ---- text that must never be renumbered -------------------------------------
FIG_REF_RE = re.compile(r"(?:Fig(?:ure)?s?\.?|Table|Tab\.|Eq\.?|Equation|Section|Sec\.|Appendix|图|表|式|附录|章节)\s*[0-9IVX]+[A-Za-z]?", re.I)
DOI_INLINE_RE = re.compile(r"\b10\.\d{4,9}/\S+")
URL_INLINE_RE = re.compile(r"https?://\S+")

CLAIM_VERB_RE = re.compile(
    r"\b(?:show|shows|shown|report|reports|reported|found|finds|demonstrate|demonstrates|indicate|indicates|"
    r"observe|observes|suggest|suggests|imply|implies|reveal|reveals|propose|proposes|conclude|concludes|"
    r"achieve|achieves|reach|reaches|yield|yields|reduce|reduces|increase|increases|improve|improves)\b",
    re.I,
)
CLAIM_VERB_CJK_RE = re.compile(r"表明|显示|发现|证明|指出|认为|提出|实现|达到|提高|降低|说明|证实|观察到|结果显示")
NUMERIC_CLAIM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|‰|times|fold)|[pn]\s*[<>=]\s*0?\.\d+|\d+\s*(?:nm|mm|cm|m|km|ms|s|min|h|Hz|kHz|MHz|GHz|dB|dBm|K|°C|V|mV|A|mA|W|mW|J|kJ|mol|mm2|cm2|m2|kg|g|mg|µg|mL|L|nm|µm|um)", re.I)


def sentence_split(text):
    """Split a paragraph into sentences while keeping offsets."""
    parts = []
    start = 0
    for match in SENT_SPLIT_RE.finditer(text):
        end = match.start()
        if end <= start:
            continue
        chunk = text[start:end]
        if chunk.strip():
            parts.append((start, end, chunk))
        start = end
    if start < len(text) and text[start:].strip():
        parts.append((start, len(text), text[start:]))
    return parts


def expand_numbers(group):
    """"1,3-5" -> [1, 3, 4, 5]."""
    numbers = []
    for piece in re.split(r"\s*[,，]\s*", group.strip()):
        if not piece:
            continue
        span = re.match(r"^(\d{1,3})\s*[\-–—]\s*(\d{1,3})$", piece)
        if span:
            low, high = int(span.group(1)), int(span.group(2))
            if 0 < high - low < 60:
                numbers.extend(range(low, high + 1))
            else:
                numbers.extend([low, high])
            continue
        if piece.isdigit():
            numbers.append(int(piece))
    seen, ordered = set(), []
    for number in numbers:
        if number not in seen:
            seen.add(number)
            ordered.append(number)
    return ordered


def format_numbers(numbers):
    """[1, 3, 4, 5] -> "1,3-5"."""
    numbers = sorted(set(numbers))
    if not numbers:
        return ""
    ranges, start, previous = [], numbers[0], numbers[0]
    for number in numbers[1:]:
        if number == previous + 1:
            previous = number
            continue
        ranges.append((start, previous))
        start = previous = number
    ranges.append((start, previous))
    pieces = []
    for low, high in ranges:
        pieces.append(str(low) if low == high else (f"{low},{high}" if high - low == 1 else f"{low}-{high}"))
    return ",".join(pieces)


def find_markers(text, bibliography=False):
    """All citation markers in a block.

    order of precedence: numeric > superscript > author-date > key > footnote,
    each marker claims its span so no character is counted twice.
    """
    markers = []
    taken = []

    def free(span):
        return all(span[1] <= a or span[0] >= b for a, b in taken)

    if not bibliography:
        for match in NUM_MARK_RE.finditer(text):
            if not free(match.span()):
                continue
            markers.append({"kind": "numeric", "raw": match.group(0), "numbers": expand_numbers(match.group(1)),
                            "char_start": match.start(), "char_end": match.end()})
            taken.append(match.span())
        for match in SUP_MARK_RE.finditer(text):
            if match.group(0).startswith("^") is False and "<sup>" not in match.group(0):
                continue
            if not free(match.span()):
                continue
            markers.append({"kind": "superscript", "raw": match.group(0),
                            "numbers": expand_numbers(match.group(1)),
                            "char_start": match.start(), "char_end": match.end()})
            taken.append(match.span())
        for match in AUTHOR_DATE_RE.finditer(text):
            if not free(match.span()):
                continue
            markers.append({"kind": "author-date", "raw": match.group(0), "author": match.group(1),
                            "year": match.group(2), "numbers": [],
                            "char_start": match.start(), "char_end": match.end()})
            taken.append(match.span())
        for match in AUTHOR_DATE_CJK_RE.finditer(text):
            if not free(match.span()):
                continue
            markers.append({"kind": "author-date", "raw": match.group(0), "author": match.group(1),
                            "year": match.group(2), "numbers": [],
                            "char_start": match.start(), "char_end": match.end()})
            taken.append(match.span())
        for match in CITE_KEY_RE.finditer(text):
            if not free(match.span()):
                continue
            markers.append({"kind": "key", "raw": match.group(0), "key": match.group(1),
                            "locator": match.group(2) or "", "numbers": [],
                            "char_start": match.start(), "char_end": match.end()})
            taken.append(match.span())
    for match in FOOTNOTE_MARK_RE.finditer(text):
        if not free(match.span()):
            continue
        markers.append({"kind": "footnote", "raw": match.group(0), "label": match.group(1), "numbers": [],
                        "char_start": match.start(), "char_end": match.end()})
        taken.append(match.span())
    markers.sort(key=lambda m: m["char_start"])
    return markers


POINTER_RE = re.compile(r"^\s*(?:Figure|Fig\.|Table|Supplementary Figure|Appendix)\s*\d+", re.I)


def is_pointer_only(sentence):
    """`Figure 2 shows ...` is a cross-reference, not a claim that needs a source."""
    text = (sentence or "").strip()
    if not POINTER_RE.match(text):
        return False
    return len(text) <= 160 and len(CLAIM_VERB_RE.findall(text)) <= 1


def needs_support(sentence):
    """Why a sentence may need a citation.  Returns (bool, reasons)."""
    reasons = []
    if is_pointer_only(sentence):
        return (False, [])
    if NUMERIC_CLAIM_RE.search(sentence):
        reasons.append("numeric_claim")
    if CLAIM_VERB_RE.search(sentence) or CLAIM_VERB_CJK_RE.search(sentence):
        reasons.append("claim_verb")
    if re.search(r"(?:根据|据|based on|as reported in|previous stud|earlier work|已有研究)", sentence, re.I):
        reasons.append("attribution")
    if re.search(r"\b(?:significant|significantly|novel|first|best|state[- ]of[- ]the[- ]art|显著|首次|最优)\b", sentence, re.I):
        reasons.append("evaluative_claim")
    return bool(reasons), reasons


def _paragraphs(text):
    """Split into paragraphs of consecutive non-empty lines, with absolute offsets."""
    groups, buffer, position = [], [], 0
    offset = 0
    for line in text.splitlines(keepends=True):
        stripped = line.rstrip("\r\n")
        if stripped.strip():
            buffer.append((offset, stripped))
        elif buffer:
            groups.append(buffer)
            buffer = []
        offset += len(line)
    if buffer:
        groups.append(buffer)
    return groups


def parse_manuscript(text):
    blocks = []
    bibliography = False
    bibliography_seen = False
    section = ""
    for group in _paragraphs(text):
        first_start, first_text = group[0]
        last_start, last_text = group[-1]
        block_start = first_start
        block_end = last_start + len(last_text)
        body = text[block_start:block_end]
        heading = HEADING_RE.match(first_text)
        if REF_HEADING_RE.match(first_text) and (heading or first_text.strip() in ("参考文献", "References")):
            bibliography = True
            bibliography_seen = True
            section = first_text.strip()
            blocks.append({"block_id": f"b{len(blocks) + 1:03d}", "kind": "heading",
                           "text": first_text.strip(), "char_start": block_start,
                           "char_end": block_end, "section": section})
            continue
        if heading and not bibliography and len(group) == 1:
            section = heading.group(2).strip()
            blocks.append({"block_id": f"b{len(blocks) + 1:03d}", "kind": "heading",
                           "level": len(heading.group(1)), "text": heading.group(2).strip(),
                           "char_start": block_start, "char_end": block_end, "section": section})
            continue
        footnote = FOOTNOTE_DEF_RE.match(first_text)
        if footnote and len(group) == 1:
            blocks.append({"block_id": f"b{len(blocks) + 1:03d}", "kind": "footnote_def",
                           "label": footnote.group(1), "text": footnote.group(2),
                           "char_start": block_start, "char_end": block_end, "section": section})
            continue
        if bibliography:
            blocks.append({"block_id": f"b{len(blocks) + 1:03d}", "kind": "bibliography",
                           "text": body, "char_start": block_start, "char_end": block_end,
                           "section": section})
            continue
        if all(TABLE_ROW_RE.match(line) for _, line in group):
            for line_start, line_text in group:
                blocks.append({"block_id": f"b{len(blocks) + 1:03d}", "kind": "table_row",
                               "text": line_text, "char_start": line_start,
                               "char_end": line_start + len(line_text), "section": section})
            continue
        if all(LIST_RE.match(line) for _, line in group):
            for line_start, line_text in group:
                blocks.append({"block_id": f"b{len(blocks) + 1:03d}", "kind": "list_item",
                               "text": line_text, "char_start": line_start,
                               "char_end": line_start + len(line_text), "section": section})
            continue
        blocks.append({"block_id": f"b{len(blocks) + 1:03d}", "kind": "para", "text": body,
                       "char_start": block_start, "char_end": block_end, "section": section})

    sentences = []
    for block in blocks:
        if block["kind"] in ("bibliography", "footnote_def", "heading"):
            block["markers"] = find_markers(block["text"], bibliography=block["kind"] == "bibliography") \
                if block["kind"] == "bibliography" else []
            continue
        block["markers"] = find_markers(block["text"])
        for start, end, chunk in sentence_split(block["text"]):
            marker_list = find_markers(chunk)
            flagged, reasons = needs_support(chunk)
            sentences.append({
                "sid": f"s{len(sentences) + 1:03d}", "block_id": block["block_id"],
                "text": chunk, "char_start": block["char_start"] + start,
                "char_end": block["char_start"] + end, "section": block["section"],
                "markers": marker_list, "needs_support": flagged,
                "support_reasons": reasons, "has_citation": bool(marker_list),
            })
    return {"text": text, "blocks": blocks, "sentences": sentences,
            "bibliography_seen": bibliography_seen,
            "stats": {"blocks": len(blocks), "sentences": len(sentences),
                      "markers": sum(len(b.get("markers") or []) for b in blocks),
                      "sentences_without_citation": sum(1 for s in sentences if not s["has_citation"]),
                      "sentences_needing_support": sum(1 for s in sentences
                                                       if s["needs_support"] and not s["has_citation"])}}


def protected_spans(text):
    """Ranges that must survive any rewrite byte for byte."""
    spans = []
    for regex, kind in ((FIG_REF_RE, "figure_ref"), (DOI_INLINE_RE, "doi"), (URL_INLINE_RE, "url")):
        for match in regex.finditer(text):
            value = match.group(0)
            if kind in ("doi", "url"):
                value = value.rstrip(".,;:)]}") 
            spans.append({"kind": kind, "text": value, "char_start": match.start(),
                          "char_end": match.start() + len(value)})
    spans.sort(key=lambda s: s["char_start"])
    return spans


def apply_replacements(text, replacements):
    """replacements: [{char_start, char_end, new_text, ...}] -> new text."""
    ordered = sorted(replacements, key=lambda r: r["char_start"])
    pieces, cursor = [], 0
    for item in ordered:
        if item["char_start"] < cursor:
            continue
        pieces.append(text[cursor:item["char_start"]])
        pieces.append(item["new_text"])
        cursor = item["char_end"]
    pieces.append(text[cursor:])
    return "".join(pieces)


def normalise_text(value):
    text = unicodedata.normalize("NFKC", value or "")
    text = text.replace("\u00ad", "").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text).strip()


def section_summary(manuscript):
    order, counts = [], {}
    for sentence in manuscript["sentences"]:
        section = sentence.get("section") or "(untitled)"
        if section not in counts:
            order.append(section)
            counts[section] = {"sentences": 0, "citations": 0, "needing": 0}
        counts[section]["sentences"] += 1
        counts[section]["citations"] += len(sentence["markers"])
        counts[section]["needing"] += 1 if sentence["needs_support"] and not sentence["has_citation"] else 0
    return [{"section": name, **counts[name]} for name in order]
