"""Tolerant reader for this challenge's corpus files.

The fixed cases ship a corpus as JSON: ``corpus-manifest.json`` (DOI, authors,
source hashes, licences), ``material.json`` (aggregated paragraph index),
``primary-material.json`` and ``secondary-material.json`` (the two papers).  A
fixed case may nest or rename things, so this module never assumes one exact
shape: it walks the documents, finds the paragraph lists, and records every
guess it had to make in ``issues`` instead of failing.

Position semantics are the organiser's JATS paragraph ids — there are no PDF
pages in this corpus and nothing here invents one.
"""
from __future__ import annotations

import hashlib
import json
import os
import re

from anchors import fold, norm_text
from docmodel import sha256_text

ROLE_HINTS = (
    ("corpus-manifest", "manifest"),
    ("manifest", "manifest"),
    ("primary-material", "primary"),
    ("secondary-material", "secondary"),
    ("material", "material"),
)

PARAGRAPH_LIST_KEYS = (
    "paragraphs",
    "paragraph",
    "sections",
    "body",
    "blocks",
    "units",
    "text_units",
    "content_units",
    "items",
    "passages",
)
# files that live in the same folder but are not corpus material
IGNORE_FILES = {
    "case.json",
    "ground_truth.json",
    "expected.json",
    "expected_outputs.json",
    "result.json",
    "answers.json",
    "task.json",
    "manifest.lock.json",
}
DOC_LIST_KEYS = ("documents", "sources", "papers", "materials", "articles", "corpus", "files")

PID_KEYS = ("paragraph_id", "paragraphId", "para_id", "jats_id", "pid", "p_id", "id", "number", "index")
TEXT_KEYS = ("text", "content", "body", "plain_text", "paragraph_text", "paragraph", "value", "sentence")
SECTION_KEYS = ("section", "section_title", "sectionHeading", "heading", "heading_text", "title")
DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"<>]+")


def _read(path):
    with open(path, "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def _file_bytes_sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def role_of(path):
    name = os.path.basename(path).lower()
    if name == "case.json":
        return "case"
    for needle, role in ROLE_HINTS:
        if needle in name:
            return role
    return "material"


def _longest_string(node):
    best = ""
    for value in node.values() if isinstance(node, dict) else []:
        if isinstance(value, str) and len(value) > len(best):
            best = value
    return best


def _pick(node, keys, default=None):
    for key in keys:
        value = node.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return default


def _looks_like_paragraph(node):
    if not isinstance(node, dict):
        return False
    text = _pick(node, TEXT_KEYS)
    if not text:
        # a paragraph may store its text under an unknown key
        text = _longest_string(node)
    return bool(text) and len(text) >= 20 and bool(_pick(node, TEXT_KEYS) or len(text) > 80)


def _walk(node, depth=0, trail=""):
    """Yield ``(path, value)`` for every node, shallowest first."""
    if depth > 8:
        return
    yield trail, node
    if isinstance(node, dict):
        for key, value in node.items():
            for item in _walk(value, depth + 1, f"{trail}.{key}"):
                yield item
    elif isinstance(node, list):
        for i, value in enumerate(node):
            for item in _walk(value, depth + 1, f"{trail}[{i}]"):
                yield item


def _find_paragraph_list(node):
    """Breadth-first search for the most plausible paragraph list."""
    best = None
    for trail, value in _walk(node):
        if not isinstance(value, list) or not value:
            continue
        sample = [item for item in value[:5] if isinstance(item, dict)]
        if not sample:
            continue
        hits = sum(1 for item in sample if _looks_like_paragraph(item))
        if hits < max(1, len(sample) // 2 + len(sample) % 2):
            continue
        named = any(key in trail.lower() for key in PARAGRAPH_LIST_KEYS)
        score = hits * 10 + (5 if named else 0) + len(value) / 1000.0
        if best is None or score > best[0]:
            best = (score, trail, value)
    return (best[1], best[2]) if best else (None, None)


def _find_doc_list(node):
    for trail, value in _walk(node):
        if not isinstance(value, list) or len(value) < 1:
            continue
        if not all(isinstance(item, dict) for item in value[:3]):
            continue
        keys = set()
        for item in value[:3]:
            keys.update(k.lower() for k in item.keys())
        if keys & {"doi", "title", "authors", "license", "licence"} and keys & {
            "paragraphs",
            "sections",
            "body",
            "content",
            "text",
        }:
            return trail, value
    return None, None


def _paragraphs_from(items, source_id, section_hint=None):
    paragraphs = []
    for i, item in enumerate(items or []):
        if not isinstance(item, dict):
            continue
        text = _pick(item, TEXT_KEYS) or _longest_string(item)
        text = norm_text(text)
        if len(text) < 2:
            continue
        pid = _pick(item, PID_KEYS)
        synthetic = False
        if not pid:
            pid = f"p{i + 1:04d}"
            synthetic = True
        section = _pick(item, SECTION_KEYS) or section_hint
        paragraphs.append(
            {
                "paragraph_id": str(pid),
                "text": text,
                "section": section,
                "order": i,
                "synthetic_id": synthetic,
                "text_sha256": sha256_text(text),
            }
        )
    return paragraphs


def _doc_meta(node, manifest_entry=None, fallback_title=None):
    meta = {}
    node = node if isinstance(node, dict) else {}
    meta["title"] = _pick(node, ("title", "paper_title", "name")) or (manifest_entry or {}).get("title") or fallback_title
    authors = node.get("authors") or node.get("author") or node.get("creator")
    if isinstance(authors, str):
        authors = [a.strip() for a in re.split(r"[;,]", authors) if a.strip()]
    if not authors and manifest_entry:
        authors = manifest_entry.get("authors") or []
    meta["authors"] = authors if isinstance(authors, list) else []
    meta["doi"] = _pick(node, ("doi", "DOI", "identifier")) or (manifest_entry or {}).get("doi")
    if not meta["doi"]:
        blob = json.dumps(node, ensure_ascii=False)[:5000]
        match = DOI_RE.search(blob)
        meta["doi"] = match.group(0) if match else None
    meta["license"] = _pick(node, ("license", "licence", "rights")) or (manifest_entry or {}).get("license")
    meta["year"] = node.get("year") if isinstance(node.get("year"), int) else None
    return meta


def parse_manifest(obj):
    """Extract ``{"entries": [...], "issues": [...]}`` from a manifest of any shape."""
    entries = []
    issues = []
    _, doc_list = _find_doc_list(obj)
    candidates = doc_list
    if not candidates:
        # a bare list of entries, or a dict keyed by doi/name
        if isinstance(obj, list):
            candidates = obj
        elif isinstance(obj, dict):
            for value in obj.values():
                if isinstance(value, list) and value and all(isinstance(v, dict) for v in value[:3]):
                    candidates = value
                    break
            if not candidates and any(k in obj for k in ("doi", "title", "authors")):
                candidates = [obj]
    for item in candidates or []:
        if not isinstance(item, dict):
            continue
        entries.append(
            {
                "source_id": _pick(item, ("source_id", "id", "slug")),
                "doi": _pick(item, ("doi", "DOI")),
                "title": _pick(item, ("title", "name")),
                "authors": item.get("authors") if isinstance(item.get("authors"), list) else [],
                "license": _pick(item, ("license", "licence", "rights")),
                "sha256": _pick(item, ("sha256", "hash", "source_sha256", "content_sha256", "digest")),
                "file": _pick(item, ("file", "filename", "name", "path")),
                "raw": item,
            }
        )
    if not entries:
        issues.append({"kind": "manifest_unparsed", "detail": "no entry list found in corpus manifest"})
    return {"entries": entries, "issues": issues, "raw": obj}


def _source_from_doc(doc, role, path, manifest_entry, index):
    source_id = (manifest_entry or {}).get("source_id") or _pick(doc, ("source_id", "paper_id", "id")) or f"S{index}"
    meta = _doc_meta(doc, manifest_entry)
    trail, paragraphs_raw = _find_paragraph_list(doc)
    paragraphs = _paragraphs_from(paragraphs_raw, source_id)
    issues = []
    if trail and not any(key in trail.lower() for key in PARAGRAPH_LIST_KEYS):
        issues.append({"kind": "paragraph_list_guess", "detail": f"used {trail or '<root>'} for {source_id}"})
    return {
        "source_id": source_id,
        "role": role,
        "file": os.path.basename(path),
        "file_sha256": _file_bytes_sha(path),
        "title": meta.get("title"),
        "authors": meta.get("authors") or [],
        "doi": meta.get("doi"),
        "license": meta.get("license"),
        "year": meta.get("year"),
        "paragraphs": paragraphs,
        "issues": issues,
    }


def load_corpus(input_dir):
    """Read every JSON file in ``input_dir`` and build the corpus model."""
    files = []
    for name in sorted(os.listdir(input_dir)):
        if not name.lower().endswith(".json"):
            continue
        if role_of(name) == "case" or name.lower() in IGNORE_FILES:
            continue
        files.append(os.path.join(input_dir, name))
    manifest = {"entries": [], "issues": [], "raw": {}}
    sources = []
    issues = []
    for path in files:
        role = role_of(path)
        try:
            obj = _read(path)
        except Exception as exc:  # noqa: BLE001 - a bad file must not kill the run
            issues.append({"kind": "json_unreadable", "detail": f"{os.path.basename(path)}: {exc}"})
            continue
        if role == "manifest":
            manifest = parse_manifest(obj)
            issues.extend(manifest.get("issues") or [])
            continue
        _, doc_list = _find_doc_list(obj)
        if doc_list:
            for i, doc in enumerate(doc_list, start=1):
                entry = _match_entry(manifest["entries"], doc, i)
                sources.append(_source_from_doc(doc, role, path, entry, i))
        else:
            entry = _match_entry(manifest["entries"], obj, 1)
            sources.append(_source_from_doc(obj, role, path, entry, 1))

    sources, dedupe_issues = _dedupe_sources(sources)
    issues.extend(dedupe_issues)
    usable = []
    for source in sources:
        if source.get("paragraphs"):
            usable.append(source)
        else:
            issues.append(
                {
                    "kind": "source_without_paragraphs",
                    "detail": f"{source.get('file')} ({source.get('source_id')}) carried no paragraphs and was skipped",
                }
            )
    sources = usable

    # assign ids where the same file produced several docs
    seen = {}
    for source in sources:
        base = source["source_id"]
        seen[base] = seen.get(base, 0) + 1
        if seen[base] > 1:
            source["source_id"] = f"{base}{seen[base]}"

    # manifest entries that never matched a file still carry metadata value
    matched_sha = {s.get("file_sha256") for s in sources}
    for entry in manifest["entries"]:
        if entry.get("sha256") and entry["sha256"] in matched_sha:
            continue
        entry["unmatched"] = True

    for source in sources:
        issues.extend(source.get("issues") or [])
        if not source.get("doi"):
            issues.append({"kind": "missing_doi", "detail": source["source_id"]})
    if len(sources) == 1:
        issues.append({"kind": "single_source", "detail": "only one paper was found in the input"})

    return {
        "sources": sources,
        "manifest": manifest,
        "issues": issues,
        "files": [os.path.basename(p) for p in files],
        "corpus_sha256": sha256_text(json.dumps([s.get("file_sha256") for s in sources])),
    }


ROLE_PRIORITY = {"primary": 0, "secondary": 1, "material": 2}


def _paragraph_fingerprint(source):
    return tuple(sorted(p.get("text_sha256") or "" for p in source.get("paragraphs") or []))


def _dedupe_sources(sources):
    """Drop the aggregate index copy of a paper that was also read directly.

    ``material.json`` repeats the paragraphs of both papers so a reader can see
    everything in one place.  Keeping both copies would double every entity, so
    an identical paragraph set with a lower role priority is treated as the
    index view and removed (the fact is recorded, not silently swallowed).
    """
    issues = []
    kept = []
    by_fingerprint = {}
    for source in sources:
        fingerprint = (source.get("doi"), _paragraph_fingerprint(source))
        if not source.get("paragraphs"):
            kept.append(source)
            continue
        existing = by_fingerprint.get(fingerprint)
        if existing is None:
            by_fingerprint[fingerprint] = source
            kept.append(source)
            continue
        winner, loser = existing, source
        if ROLE_PRIORITY.get(loser.get("role"), 3) < ROLE_PRIORITY.get(winner.get("role"), 3):
            winner, loser = loser, winner
            kept[kept.index(existing)] = winner
        issues.append(
            {
                "kind": "duplicate_material_view",
                "detail": f"{loser.get('file')} repeats {winner.get('source_id')} paragraphs; kept the direct copy",
            }
        )
    return kept, issues


def _match_entry(entries, doc, order):
    """Match a document to a manifest entry by DOI, file name or position."""
    blob = json.dumps(doc, ensure_ascii=False)[:4000]
    doi_match = DOI_RE.search(blob)
    doi = doi_match.group(0) if doi_match else None
    for entry in entries or []:
        if doi and entry.get("doi") and fold(entry["doi"]) == fold(doi):
            return entry
    for entry in entries or []:
        if entry.get("title") and entry["title"].lower()[:40] in blob.lower():
            return entry
    if order - 1 < len(entries or []):
        return entries[order - 1]
    return None


def load_case(input_dir):
    path = os.path.join(input_dir, "case.json")
    if not os.path.isfile(path):
        return {}, "none", None, ""
    try:
        case = _read(path)
    except Exception:  # noqa: BLE001
        return {}, "none", None, ""
    return case, *(_contract(case))


def _contract(case):
    from docmodel import find_contract

    mode, spec, path = find_contract(case or {})
    return mode, spec, path


def read_task(input_dir):
    for name in ("task.md", "task.txt", "TASK.md"):
        path = os.path.join(input_dir, name)
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
                return handle.read()
    return ""
