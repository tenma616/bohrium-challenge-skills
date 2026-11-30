"""Entity extraction that refuses to invent things.

Two sources of entities:

* deterministic candidates (acronym definitions, metric+value mentions,
  capitalised technical phrases) which need no model call; and
* model answers, normalised and then *grounded*: an entity survives only when
  its surface string is a verbatim substring of the paragraph it claims.

Node identity is ``E:<type>:<hash10 of the folded label>`` so ids are stable
across runs; the alias layer decides whether two labels denote one node.
"""
from __future__ import annotations

import re

from anchors import contains_surface, fold, locate_quote, norm_text

TYPES = (
    "researcher",
    "material",
    "method",
    "task",
    "metric",
    "dataset",
    "finding",
    "system",
)

TYPE_ALIASES = {
    "sample": "material",
    "substance": "material",
    "chemical": "material",
    "device": "system",
    "instrument": "system",
    "model": "system",
    "tool": "method",
    "approach": "method",
    "technique": "method",
    "algorithm": "method",
    "person": "researcher",
    "author": "researcher",
    "group": "researcher",
    "benchmark": "dataset",
    "corpus": "dataset",
    "data": "dataset",
    "result": "finding",
    "claim": "finding",
    "conclusion": "finding",
    "measurement": "metric",
    "indicator": "metric",
    "task_type": "task",
    "application": "task",
}

_ACRONYM_DEF_RE = re.compile(
    r"(?P<full>[A-Za-z][A-Za-z0-9\-]*(?:\s+[A-Za-z0-9\-]+){0,6})\s*\((?P<acr>[A-Z][A-Za-z0-9\-]{1,9})\)"
)
_AKA_RE = re.compile(r"(?P<a>[A-Za-z0-9\-]{3,60})\s*\((?:also known as|aka|formerly)[\s:]+(?P<b>[A-Za-z0-9\-]{2,60})\)", re.I)
_NUM_UNIT_RE = re.compile(
    r"(?<![\w.])(?P<num>\d+(?:\.\d+)?)\s*-?\s*(?P<unit>Gb/s|Mb/s|kV|mV|V|dBm|dB|mW|µW|uW|W|nm|µm|um|mm|cm|inch(?:es)?|hours?|degrees C|°C|%|GHz|MHz|kHz)(?![\w])",
    re.I,
)
_CAP_PHRASE_RE = re.compile(r"\b([A-Z][A-Za-z0-9\-]*(?:\s+(?:of|and|for|in|on)?\s*[A-Z][A-Za-z0-9\-]*){1,4})\b")
_SAMPLE_RE = re.compile(r"\bsample\s+([A-Z][A-Za-z0-9\-]{0,3})\b")
_SENTENCE_RE = re.compile(r"[^.!?]*[.!?]")
_METRIC_PHRASE_RE = re.compile(
    r"\b(?:(?:insertion|drive|half-wave|peak-to-peak|optical|peak|average|static|dynamic|damage|energy|conversion|modulation|bit|data|symbol|extinction|return)\s+)?"
    r"(?:loss|voltage|efficiency|bandwidth|threshold|rate|power)\b",
    re.I,
)

MATERIAL_HINTS = ("niobate", "silicon", "film", "wafer", "oxide", "nitride", "polymer", "glass", "crystal", "alloy")
SYSTEM_HINTS = ("modulator", "laser", "detector", "amplifier", "transceiver", "sensor", "device", "circuit", "chip")
METRIC_HINTS = ("loss", "voltage", "efficiency", "threshold", "bandwidth", "rate", "power", "temperature", "speed")
METRIC_WORDS = {
    "voltage",
    "loss",
    "efficiency",
    "threshold",
    "bandwidth",
    "rate",
    "power",
    "temperature",
    "speed",
    "current",
    "gain",
    "noise",
    "duration",
    "time",
    "hours",
    "frequency",
    "error",
    "precision",
    "accuracy",
    "latency",
    "throughput",
}
LEAD_WORDS = {
    "we",
    "our",
    "here",
    "the",
    "this",
    "these",
    "a",
    "an",
    "in",
    "on",
    "for",
    "of",
    "and",
    "with",
    "by",
    "at",
    "as",
    "is",
    "are",
    "was",
    "were",
    "using",
    "use",
    "study",
    "demonstrate",
    "measured",
}


def entity_key(label, etype):
    """Stable node id from the folded label; never from a row number."""
    folded = re.sub(r"[^0-9a-z]+", "-", fold(label)).strip("-")
    from docmodel import sha256_text

    return f"E:{etype}:{sha256_text(folded)[:10]}"


def canonical_label(label):
    """Trim punctuation and collapse whitespace, keeping the paper's casing."""
    label = norm_text(label or "")
    label = label.strip(" ,;:()[]\"'")
    return label


def guess_type(label, quote=""):
    low = fold(label)
    context = fold(f"{label} {quote}")
    if low.startswith("sample") or "sample " in low:
        return "material"
    if any(hint in low for hint in SYSTEM_HINTS) or any(hint in low for hint in ("model a", "model b")):
        return "system"
    if any(hint in low for hint in MATERIAL_HINTS):
        return "material"
    if any(hint in low for hint in METRIC_HINTS) and not any(h in low for h in SYSTEM_HINTS):
        return "metric"
    if re.fullmatch(r"[A-Z][a-z]+ [A-Z][a-z]+", label.strip()):
        return "researcher"
    if any(hint in context for hint in ("we measure", "we use", "we fabricate", "we apply")):
        return "method"
    return "method"


def clean_phrase(phrase):
    """Drop leading pronouns/articles and trailing connectives from a phrase."""
    words = [w for w in re.split(r"\s+", (phrase or "").strip()) if w]
    while words and words[0].lower().strip(".,;:") in LEAD_WORDS:
        words.pop(0)
    while words and words[-1].lower().strip(".,;:") in LEAD_WORDS:
        words.pop()
    if len(words) < 2:
        return ""
    return " ".join(words)


def sentence_around(text, pos, limit=300):
    """Return the sentence that contains ``pos`` (clipped to ``limit``)."""
    if not text:
        return ""
    start = 0
    for match in re.finditer(r"[.!?]\s", text):
        if match.end() <= pos:
            start = match.end()
        else:
            break
    end = len(text)
    for match in re.finditer(r"[.!?](\s|$)", text[math_pos(start):]):
        end = start + match.start() + 1
        break
    sentence = text[start:end].strip()
    return sentence[:limit]


def math_pos(value):
    return max(0, int(value))


def descriptors(text, window=None):
    """Numeric descriptors (``2.5 V``, ``6-inch``) used to separate look-alikes."""
    found = set()
    for match in _NUM_UNIT_RE.finditer(text or ""):
        unit = match.group("unit").lower()
        if unit.startswith("hour"):
            unit = "hour"
        elif unit.startswith("inch"):
            unit = "inch"
        found.add(f"{match.group('num')}{unit}")
    return found


def candidate_chunks(sources, max_chars=1200, max_chunks=24):
    """Group paragraphs into prompt-sized chunks that keep paragraph ids visible."""
    chunks = []
    current = []
    size = 0
    for source in sources or []:
        for para in source.get("paragraphs") or []:
            line = f"[{source['source_id']} {para['paragraph_id']} {para.get('section') or 'body'}] {para['text']}"
            if current and size + len(line) > max_chars:
                chunks.append({"chunk_id": f"c{len(chunks) + 1:03d}", "lines": list(current)})
                current = []
                size = 0
            current.append(line)
            size += len(line) + 1
    if current:
        chunks.append({"chunk_id": f"c{len(chunks) + 1:03d}", "lines": list(current)})
    chunks = chunks[:max_chunks]
    for chunk in chunks:
        chunk["text"] = "\n".join(chunk["lines"])
    return chunks


def deterministic_entities(source, limit=200):
    """Entities that can be read off the text without a model call."""
    out = []
    seen = set()
    for para in source.get("paragraphs") or []:
        text = para.get("text") or ""
        pid = para.get("paragraph_id")

        def add(label, etype, match_start, match_end, rule):
            label = canonical_label(label)
            if not label or len(label) < 3:
                return
            key = (pid, fold(label))
            if key in seen:
                return
            seen.add(key)
            quote = text[match_start:match_end].strip()[:300]
            out.append(
                {
                    "label": label,
                    "surface": text[match_start:match_end].strip(),
                    "type": etype,
                    "paragraph_id": pid,
                    "quote": quote or text[:200],
                    "aliases": [],
                    "rule": rule,
                }
            )

        for match in _ACRONYM_DEF_RE.finditer(text):
            raw_full = match.group("full")
            full = clean_phrase(raw_full)
            acr = match.group("acr")
            if not full or len(full.split()) < 2:
                continue
            shift = raw_full.find(full)
            full_start = match.start("full") + (shift if shift > 0 else 0)
            add(full, guess_type(full, text), full_start, full_start + len(full), "acronym_definition")
            add(acr, guess_type(full, text), match.start("acr"), match.end("acr"), "acronym_definition")

        for match in _SAMPLE_RE.finditer(text):
            add(f"sample {match.group(1)}", "material", match.start(), match.end(), "sample_mention")

        for match in _NUM_UNIT_RE.finditer(text):
            window_start = max(0, match.start() - 60)
            prefix = text[window_start:match.start()]
            words = re.findall(r"([A-Za-z][A-Za-z\-]{2,})\s+(?:of|was|were|reached|reaches|at|to)?\s*$", prefix)
            if words:
                metric = words[-1]
                if metric.lower() in METRIC_WORDS:
                    add(metric, "metric", match.start() - len(metric), match.start(), "metric_value")
        for match in _METRIC_PHRASE_RE.finditer(text):
            phrase = match.group(0).strip()
            if phrase:
                add(phrase, "metric", match.start(), match.end(), "metric_phrase")
        for match in _CAP_PHRASE_RE.finditer(text):
            phrase = clean_phrase(match.group(1))
            if not phrase or len(phrase.split()) < 2:
                continue
            tail = text[match.end(1) :]
            last_token = phrase.split()[-1]
            if re.match(r"\s+[a-z]", tail) and last_token[:1].isupper():
                # e.g. "TFLN Mach-Zehnder" cut out of "TFLN Mach-Zehnder modulators"
                continue
            offset = match.group(1).find(phrase)
            start = match.start(1) + (offset if offset > 0 else 0)
            add(phrase, guess_type(phrase, text), start, start + len(phrase), "capitalised_phrase")
    # drop phrases that are a strict prefix of a longer label of the same type
    def is_prefix(short, long):
        fs, fl = fold(short), fold(long)
        return fs != fl and fl.startswith(fs + " ")

    out = [
        entity
        for entity in out
        if not any(
            other is not entity
            and other.get("type") == entity.get("type")
            and is_prefix(entity["label"], other["label"])
            for other in out
        )
    ]
    return out[:limit]


def normalise_entity(raw, source, para_lookup):
    """Validate one model/deterministic entity against its paragraph text."""
    issues = []
    if not isinstance(raw, dict):
        return None, [{"kind": "entity_malformed", "detail": str(raw)[:120]}]
    label = canonical_label(raw.get("label") or raw.get("name") or raw.get("surface"))
    surface = canonical_label(raw.get("surface") or label)
    pid = str(raw.get("paragraph_id") or raw.get("pid") or "").strip()
    if not label:
        return None, [{"kind": "entity_without_label", "detail": json_short(raw)}]
    etype = str(raw.get("type") or "").strip().lower()
    etype = TYPE_ALIASES.get(etype, etype)
    quote = norm_text(raw.get("quote") or "")
    if not quote:
        quote = surface

    paragraphs = {p["paragraph_id"]: p for p in source.get("paragraphs") or []}
    if pid and pid not in paragraphs:
        issues.append({"kind": "unknown_paragraph", "detail": f"{label} claims {pid} in {source['source_id']}", "severity": "high"})
        pid = ""
    if not pid:
        for candidate in source.get("paragraphs") or []:
            if contains_surface(candidate.get("text") or "", surface) or contains_surface(candidate.get("text") or "", label):
                pid = candidate["paragraph_id"]
                issues.append({"kind": "paragraph_repaired", "detail": f"{label} matched in {pid}", "severity": "low"})
                break
    if not pid:
        return None, issues + [{"kind": "entity_not_grounded", "detail": f"{label} not found in {source['source_id']}", "severity": "high"}]

    para_text = paragraphs[pid]["text"]
    located = locate_quote(surface, para_text)
    if not located["found"]:
        located = locate_quote(label, para_text)
    if not located["found"]:
        return None, issues + [
            {
                "kind": "entity_not_grounded",
                "detail": f"{label}: surface {surface!r} not a substring of {source['source_id']} {pid}",
                "severity": "high",
            }
        ]
    if not etype or etype not in TYPES:
        issues.append({"kind": "entity_type_guessed", "detail": f"{label}: {raw.get('type')!r}", "severity": "low"})
        etype = guess_type(label, quote)

    sentence = quote if quote and contains_surface(quote, surface) else sentence_around(para_text, located["char_start"])
    if not quote or not contains_surface(quote, surface):
        issues.append({"kind": "entity_quote_repaired", "detail": f"{label}: quote did not contain the surface", "severity": "low"})
        quote = sentence

    return {
        "label": label,
        "surface": surface,
        "type": etype,
        "source_id": source["source_id"],
        "paragraph_id": pid,
        "char_start": located["char_start"],
        "char_end": located["char_end"],
        "quote": quote[:300],
        "aliases": [canonical_label(a) for a in (raw.get("aliases") or []) if isinstance(a, str) and a.strip()],
        "verbatim": located["verbatim"],
        "rule": raw.get("rule") or "model",
    }, issues


def json_short(value):
    import json

    try:
        return json.dumps(value, ensure_ascii=False)[:160]
    except (TypeError, ValueError):
        return str(value)[:160]


def attributes_for(entity, source):
    """Numeric descriptors of the paragraph a mention sits in."""
    for para in source.get("paragraphs") or []:
        if para.get("paragraph_id") == entity.get("paragraph_id"):
            return descriptors(para.get("text") or "")
    return set()
