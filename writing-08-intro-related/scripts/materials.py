"""Read the case input: the paper material, the reference library, the constraints.

Nothing in this module invents content.  Every string it returns was found in a
file under the input directory, and every record keeps the file it came from so
the evidence index can point back at it.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import library as lib

CASE_NAMES = ("case.json",)
PAPER_NAMES = ("paper.json", "paper.md", "draft.md", "manuscript.md", "material.md")
LIB_NAMES = ("library.bib", "library.json", "references.bib", "library.ris", "library.csl.json")
ABSTRACT_NAMES = ("abstracts.json", "summaries.json")
NOTE_NAMES = ("notes.md", "related-work-notes.md", "reading-notes.md")

IGNORE = {"case.json", "ground_truth.json", "expected.json", "result.json", "task.json"}

HEADING_RE = re.compile(r"^(#{1,6})\s+(\S.*)$")
CAPTION_RE = re.compile(r"^\s*(?:\*\*)?(Figure|Fig\.?|Table)\s*(\d+[A-Za-z]?)\s*[:.\-–—]\s*(.+)$", re.I)
LIMIT_RE = re.compile(
    r"\b(limited to|only (?:works|applies|supports|for)|cannot|fails to|does not|no longer|"
    r"assumes|requires|caveat|remains (?:open|unclear)|future work|left for)\b", re.I)
NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:%|ms|s|hz|km|m|mm|db|gb|tb|×|x)?\b", re.I)


# ---------------------------------------------------------------- helpers
def read_text(path):
    return Path(path).read_text(encoding="utf-8-sig", errors="replace")


def read_json(path, default=None):
    try:
        return json.loads(read_text(path))
    except Exception:
        return default if default is not None else {}


def find_first(directory, names):
    for name in names:
        path = Path(directory) / name
        if path.is_file():
            return path
    return None


def sentences(text):
    parts = re.split(r"(?<=[.!?。！？])\s+|\n{2,}", text or "")
    return [part.strip() for part in parts if part.strip()]


def is_limitation(sentence):
    return bool(LIMIT_RE.search(sentence or ""))


def split_sections(markdown):
    """Split markdown into sections, keeping the heading text as the title."""
    sections, current = [], {"id": "s00", "title": "Front matter", "level": 0, "lines": []}
    for line in (markdown or "").splitlines():
        match = HEADING_RE.match(line)
        if match:
            if current["lines"] or current["level"]:
                sections.append(current)
            current = {
                "id": f"s{len(sections) + 1:02d}",
                "title": match.group(2).strip(),
                "level": len(match.group(1)),
                "lines": [],
            }
            continue
        current["lines"].append(line)
    sections.append(current)
    for section in sections:
        section["text"] = "\n".join(section.pop("lines")).strip()
    return [section for section in sections if section["text"] or section["title"] != "Front matter"]


def collect_captions(markdown):
    figures, tables = [], []
    for line in (markdown or "").splitlines():
        match = CAPTION_RE.match(line)
        if not match:
            continue
        kind, number, caption = match.group(1).lower(), match.group(2), match.group(3).strip()
        item = {"id": f"{'fig' if kind.startswith('fig') else 'tab'}{number}", "number": number,
                "caption": caption}
        (figures if kind.startswith("fig") else tables).append(item)
    return figures, tables


def _enrich(records, bib_text, abstracts):
    """Attach abstract / keywords / limitations text that the bib parser drops."""
    by_key = {}
    if bib_text:
        for entry in lib.parse_bibtex(bib_text):
            fields = {key: lib.debrace(value) for key, value in entry["fields"].items()}
            by_key[entry["key"]] = fields
    for record in records:
        fields = by_key.get(record.get("key"), {})
        extra = abstracts.get(record.get("key")) or abstracts.get(record.get("rid")) or {}
        abstract = fields.get("abstract") or (extra.get("abstract") if isinstance(extra, dict) else extra) or ""
        record["abstract"] = re.sub(r"\s+", " ", abstract).strip()
        keywords = fields.get("keywords") or fields.get("keyword") or ""
        record["keywords"] = [item.strip() for item in re.split(r"[;,]", keywords) if item.strip()]
        note = fields.get("note") or fields.get("annote") or ""
        record["note"] = re.sub(r"\s+", " ", note).strip()
        record["limitations"] = [s for s in sentences(record["abstract"] + " " + record["note"])
                                 if is_limitation(s)]
        record["summary"] = record["abstract"] or record["note"]
    return records


def load_paper(directory):
    path = find_first(directory, PAPER_NAMES)
    if path is None:
        return None
    if path.suffix == ".json":
        data = read_json(path)
        sections = data.get("sections") or []
        for index, section in enumerate(sections):
            section.setdefault("id", f"s{index + 1:02d}")
            section.setdefault("level", 1)
            section.setdefault("text", "")
        paper = {
            "title": data.get("title", ""), "authors": data.get("authors", []),
            "year": data.get("year"), "abstract": data.get("abstract", ""),
            "sections": sections,
            "figures": data.get("figures") or [],
            "tables": data.get("tables") or [],
            "results": data.get("results") or [],
            "limitations": data.get("limitations") or [],
            "contributions": data.get("contributions") or [],
        }
        paper["source"] = str(path)
        return paper
    markdown = read_text(path)
    figures, tables = collect_captions(markdown)
    title_match = re.search(r"^\s*#\s+(.+)$", markdown, re.M)
    paper = {
        "title": title_match.group(1).strip() if title_match else path.stem,
        "authors": [], "year": None, "abstract": "",
        "sections": split_sections(markdown),
        "figures": figures, "tables": tables, "results": [], "limitations": [],
        "contributions": [],
        "source": str(path),
    }
    for section in paper["sections"]:
        if section["title"].lower().startswith("abstract"):
            paper["abstract"] = section["text"]
    paper["limitations"] = [s for s in sentences(markdown) if is_limitation(s)][:20]
    return paper


def load_records(directory):
    path = find_first(directory, LIB_NAMES)
    if path is None:
        return [], "none", []
    if path.suffix == ".json":
        data = read_json(path)
        if isinstance(data, list):
            records = [lib.base_record(**{k: v for k, v in item.items() if k in lib.base_record().__iter__()})
                       for item in data]
            for index, record in enumerate(records):
                record["rid"] = record.get("rid") or f"r{index:03d}"
                record["key"] = record.get("key") or record["rid"]
            return records, "json", []
        records = []
        return records, "json", []
    text = read_text(path)
    if path.suffix == ".ris":
        records, fmt, issues = lib.load_library(path)
        return records, fmt, issues
    if "csl" in path.name:
        records, fmt, issues = lib.load_library(path)
        return records, fmt, issues
    records, fmt, issues = lib.load_library(path)
    abstracts = {}
    abstract_path = find_first(directory, ABSTRACT_NAMES)
    if abstract_path is not None:
        abstracts = read_json(abstract_path, {})
    records = _enrich(records, text, abstracts)
    return records, fmt, issues


def load(input_dir):
    directory = Path(input_dir)
    case_path = find_first(directory, CASE_NAMES)
    case = read_json(case_path) if case_path else {}
    contract = case.get("output_contract") or {}
    paper = load_paper(directory)
    records, fmt, issues = load_records(directory)
    notes_path = find_first(directory, NOTE_NAMES)
    notes = read_text(notes_path) if notes_path else ""
    problems = list(issues)
    if paper is None:
        problems.append({"kind": "no_paper_material", "severity": "high",
                         "detail": "expected one of " + ", ".join(PAPER_NAMES)})
    if not records:
        problems.append({"kind": "empty_library", "severity": "high",
                         "detail": "expected one of " + ", ".join(LIB_NAMES)})
    files = sorted(str(p.relative_to(directory)) for p in directory.rglob("*")
                   if p.is_file() and p.name not in IGNORE)
    return {
        "case": case, "case_id": case.get("case_id") or "unknown-case",
        "contract": contract, "paper": paper, "records": records,
        "library_format": fmt, "notes": notes, "issues": problems, "files": files,
        "language": case.get("language") or "en",
    }


def abstract_sentences(record):
    return sentences(record.get("summary") or record.get("abstract") or "")


def record_label(record):
    first = (record.get("authors") or [{}])[0]
    family = first.get("family") or first.get("name") or ""
    year = record.get("year") or "n.d."
    return f"{family} {year}".strip()


def numbers_in(text):
    return [match.group(0).strip() for match in NUMBER_RE.finditer(text or "")]


if __name__ == "__main__":  # pragma: no cover - manual probe
    import sys
    data = load(sys.argv[1] if len(sys.argv) > 1 else ".")
    print(json.dumps({"case_id": data["case_id"],
                      "paper": (data["paper"] or {}).get("title"),
                      "sections": len((data["paper"] or {}).get("sections") or []),
                      "records": len(data["records"]), "issues": data["issues"]},
                     ensure_ascii=False, indent=1))
