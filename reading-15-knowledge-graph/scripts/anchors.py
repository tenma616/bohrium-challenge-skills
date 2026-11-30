"""Text anchoring: the one place where "the same text" is defined.

Every entity and relation this Skill emits must point at a real paragraph of a
real source and quote a verbatim span of it.  The corpus in this challenge is
JATS-style paragraph JSON, so an anchor is

    (source_id, paragraph_id, char_start, char_end, quote)

with offsets measured in the *folded* text (NFKC, soft hyphens removed, runs of
whitespace collapsed to one space).  ``locate_quote`` maps a folded match back
to original character offsets so a reader can slice the paragraph text and see
exactly what supported the claim.

No page numbers exist in this corpus and this module never invents one.
"""
from __future__ import annotations

import re
import unicodedata

_SOFT_HYPHEN = "\u00ad"
_WS = re.compile(r"\s+")

REPORTED_RE = re.compile(
    r"\b(et al\.?|reported by|according to|as shown in|previous(?:ly)? (?:studies|work))\b",
    re.IGNORECASE,
)


def norm_text(text: str) -> str:
    """NFKC + strip soft hyphens + collapse whitespace (case preserved)."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    text = text.replace(_SOFT_HYPHEN, "")
    return _WS.sub(" ", text).strip()


def fold(text: str) -> str:
    """Comparison form: ``norm_text`` and case-folded."""
    return norm_text(text).casefold()


def fold_with_map(text: str):
    """Return ``(folded, index_map)``.

    ``index_map[i]`` is the offset in *text* that produced ``folded[i]``, which
    is what lets us report ASCII offsets for a folded match.
    """
    chars = []
    index = []
    prev_space = True
    for i, ch in enumerate(text or ""):
        if ch == _SOFT_HYPHEN:
            continue
        for c in unicodedata.normalize("NFKC", ch):
            if c.isspace():
                if prev_space:
                    continue
                chars.append(" ")
                index.append(i)
                prev_space = True
                continue
            folded_char = c.casefold()
            if len(folded_char) != 1:
                folded_char = c.lower()
            if len(folded_char) != 1:
                folded_char = c
            for part in folded_char:
                chars.append(part)
                index.append(i)
            prev_space = False
    while chars and chars[-1] == " ":
        chars.pop()
        index.pop()
    while chars and chars[0] == " ":
        chars.pop(0)
        index.pop(0)
    return "".join(chars), index


def locate_quote(quote: str, text: str):
    """Find ``quote`` inside ``text``; return anchor info or an empty result."""
    folded_text, index_map = fold_with_map(text or "")
    folded_quote = fold(quote)
    result = {
        "found": False,
        "char_start": None,
        "char_end": None,
        "verbatim": False,
        "span_text": "",
    }
    if not folded_quote or not folded_text:
        return result
    pos = folded_text.find(folded_quote)
    if pos < 0:
        return result
    start = index_map[pos]
    end = index_map[pos + len(folded_quote) - 1] + 1
    span = (text or "")[start:end]
    result.update(
        found=True,
        char_start=start,
        char_end=end,
        span_text=span,
        verbatim=fold(span) == folded_quote,
    )
    return result


def span_text(text: str, char_start, char_end) -> str:
    """Slice a paragraph by stored offsets, tolerating None."""
    if char_start is None or char_end is None:
        return ""
    try:
        return (text or "")[int(char_start):int(char_end)]
    except (TypeError, ValueError):
        return ""


def contains_surface(quote: str, surface: str) -> bool:
    """True when ``surface`` appears in the quote on word boundaries."""
    if not quote or not surface:
        return False
    needle = fold(surface)
    haystack = fold(quote)
    if not needle:
        return False
    start = 0
    while True:
        pos = haystack.find(needle, start)
        if pos < 0:
            return False
        before = haystack[pos - 1] if pos > 0 else " "
        after_pos = pos + len(needle)
        after = haystack[after_pos] if after_pos < len(haystack) else " "
        if not before.isalnum() and not after.isalnum():
            return True
        # acronyms commonly appear in parentheses or followed by punctuation
        if not after.isalnum() and not before.isalnum():
            return True
        start = pos + 1


def pkey(source_id: str, paragraph_id: str) -> str:
    """Compound key used by indexes: paragraph ids are unique per source only."""
    return f"{source_id}::{paragraph_id}"


def paragraph_index(sources):
    """``{compound_key: paragraph_record}`` for every paragraph of every source."""
    index = {}
    for source in sources or []:
        source_id = source.get("source_id") or "S?"
        for para in source.get("paragraphs") or []:
            pid = str(para.get("paragraph_id") or "")
            if not pid:
                continue
            record = dict(para)
            record["source_id"] = source_id
            record["key"] = pkey(source_id, pid)
            record["folded"] = fold(para.get("text") or "")
            index[record["key"]] = record
    return index


def is_reported(text: str) -> bool:
    """Heuristic: the paragraph voices somebody else's result, not the authors'."""
    return bool(REPORTED_RE.search(text or ""))
