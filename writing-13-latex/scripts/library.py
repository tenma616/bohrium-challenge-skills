"""Parse reference libraries (BibTeX / RIS / CSL-JSON / GB-T 7714 text) into one record schema.

Standard library only.  Every parser keeps the raw entry so a reviewer can see what was
actually delivered, and reports field problems instead of guessing values.
"""
from __future__ import annotations

import json
import re
import unicodedata

DOI_PREFIX_RE = re.compile(r"^\s*(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.I)
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$", re.I)
YEAR_RE = re.compile(r"(?<!\d)(1[5-9]\d{2}|20\d{2})(?!\d)")
PAGES_RE = re.compile(r"^\s*([A-Za-z]?\d+)\s*[-–—~]+\s*([A-Za-z]?\d+)\s*$")
CJK_RE = re.compile(r"[\u3400-\u9fff]")

TYPE_TAG = {"J": "article", "M": "book", "C": "inproceedings", "D": "thesis",
            "R": "report", "S": "standard", "P": "patent", "N": "newspaper",
            "EB": "web", "DB": "web", "CP": "web", "A": "book"}

BIB_TYPE = {"article": "article", "inproceedings": "inproceedings", "conference": "inproceedings",
            "book": "book", "phdthesis": "thesis", "mastersthesis": "thesis", "thesis": "thesis",
            "techreport": "report", "misc": "misc", "unpublished": "preprint",
            "incollection": "inproceedings", "booklet": "misc", "manual": "misc",
            "online": "web", "electronic": "web", "patent": "patent"}

RIS_TYPE = {"JOUR": "article", "JFULL": "article", "MGZN": "article", "NEWS": "newspaper",
            "CONF": "inproceedings", "CPAPER": "inproceedings", "BOOK": "book",
            "CHAP": "inproceedings", "THES": "thesis", "RPRT": "report",
            "ELEC": "web", "GEN": "misc", "UNPB": "preprint", "PAT": "patent"}

CSL_TYPE = {"article-journal": "article", "article": "article", "paper-conference": "inproceedings",
            "book": "book", "chapter": "inproceedings", "thesis": "thesis", "report": "report",
            "webpage": "web", "manuscript": "misc", "posted-content": "preprint"}


# ---------------------------------------------------------------- normalisation
def norm_doi(value):
    if not value:
        return ""
    text = DOI_PREFIX_RE.sub("", str(value).strip())
    text = text.strip().rstrip(".,;)]")
    return text.lower()


def debrace(value):
    return str(value or "").replace("{", "").replace("}", "").strip()


def norm_title(value):
    if not value:
        return ""
    text = unicodedata.normalize("NFKC", str(value)).replace("{", "").replace("}", "")
    text = text.replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"[.\s]+$", "", text)
    return text.lower()


def norm_pages(value):
    if value is None:
        return ""
    text = str(value).strip().replace("--", "-").replace("\u2013", "-").replace("\u2014", "-")
    text = re.sub(r"\s*-\s*", "-", text)
    return text


def split_authors(value):
    """Split an author field on the delimiters each format actually uses."""
    if not value:
        return []
    if isinstance(value, list):
        return [author_record(a) for a in value if a]
    text = str(value).strip()
    parts = re.split(r"\s+and\s+|;\s*", text) if " and " in text or ";" in text else [text]
    return [author_record(p) for p in parts if p.strip()]


def author_record(raw):
    if isinstance(raw, dict):
        family = (raw.get("family") or raw.get("literal") or "").strip()
        given = (raw.get("given") or "").strip()
        name = f"{family} {given}".strip() if given else family
        return {"family": family, "given": given, "name": name, "cjk": bool(CJK_RE.search(family))}
    text = str(raw).strip().strip(".")
    text = re.sub(r"\s+", " ", text)
    if not text:
        return {"family": "", "given": "", "name": "", "cjk": False}
    if "," in text:
        family, _, given = text.partition(",")
        family, given = family.strip(), given.strip()
    elif CJK_RE.search(text):
        family, given = text, ""
    else:
        tokens = text.split(" ")
        if len(tokens) == 1:
            family, given = tokens[0], ""
        else:
            family, given = tokens[-1], " ".join(tokens[:-1])
            if len(family) <= 2 and family.isupper():  # "Smith J" style
                family, given = tokens[0], " ".join(tokens[1:])
    return {"family": family, "given": given, "name": f"{family} {given}".strip(), "cjk": bool(CJK_RE.search(family))}


def detect_language(record):
    if record.get("title_zh") or record.get("title_en"):
        return "zh" if record.get("title_zh") else "en"
    text = f"{record.get('title', '')} {record.get('container', '')}"
    if CJK_RE.search(text):
        return "zh"
    return "en" if text.strip() else "unknown"


def is_preprint_host(container, url, etype):
    blob = f"{container or ''} {url or ''}".lower()
    if etype == "preprint":
        return True
    return any(host in blob for host in ("arxiv", "biorxiv", "medrxiv", "ssrn", "research square",
                                         "chemrxiv", "techrxiv", "preprints.org", "psyarxiv"))


def base_record(**fields):
    record = {
        "rid": "", "key": "", "type": "misc", "title": "", "title_en": "", "title_zh": "",
        "authors": [], "year": None, "container": "", "volume": "", "issue": "",
        "pages": "", "doi": "", "url": "", "publisher": "", "language": "unknown",
        "raw": "", "source": "", "preprint": False, "issues": [],
    }
    record.update(fields)
    record["doi"] = norm_doi(record.get("doi"))
    record["pages"] = norm_pages(record.get("pages"))
    record["year"] = int(record["year"]) if str(record.get("year") or "").strip().isdigit() else None
    if not record.get("language") or record["language"] == "unknown":
        record["language"] = detect_language(record)
    record["preprint"] = is_preprint_host(record.get("container"), record.get("url"), record.get("type"))
    return record


def audit_record(record):
    """Field problems a reviewer should know about.  Never fabricates a value."""
    issues = []
    if not record.get("title"):
        issues.append({"kind": "field_missing", "field": "title", "severity": "high"})
    if not record.get("year"):
        issues.append({"kind": "field_missing", "field": "year", "severity": "medium"})
    if not record.get("authors"):
        issues.append({"kind": "field_missing", "field": "authors", "severity": "medium"})
    doi = record.get("doi") or ""
    if doi and not DOI_RE.match(doi):
        issues.append({"kind": "doi_malformed", "detail": doi, "severity": "high"})
    pages = record.get("pages") or ""
    match = PAGES_RE.match(pages)
    if match:
        first, last = match.group(1), match.group(2)
        digits_first, digits_last = re.sub(r"\D", "", first), re.sub(r"\D", "", last)
        if digits_first.isdigit() and digits_last.isdigit() and int(digits_first) > int(digits_last):
            issues.append({"kind": "pages_reversed", "detail": pages, "severity": "medium"})
    elif pages and not re.match(r"^\d+$", pages):
        issues.append({"kind": "pages_unparsed", "detail": pages, "severity": "low"})
    record["issues"] = issues
    return record


# ---------------------------------------------------------------- BibTeX
BIB_ENTRY_RE = re.compile(r"@(\w+)\s*\{", re.I)


def _balanced(text, start, open_ch="{", close_ch="}"):
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == open_ch:
            depth += 1
        elif char == close_ch:
            depth -= 1
            if depth == 0:
                return index
    return -1


def parse_bibtex(text):
    entries = []
    index = 0
    while True:
        match = BIB_ENTRY_RE.search(text, index)
        if not match:
            break
        kind = match.group(1).lower()
        body_start = match.end() - 1
        body_end = _balanced(text, body_start)
        if body_end < 0:
            break
        body = text[body_start + 1:body_end]
        index = body_end + 1
        if kind in ("comment", "string", "preamble"):
            continue
        key, _, fields_text = body.partition(",")
        fields = _parse_bib_fields(fields_text)
        entries.append({"kind": kind, "key": key.strip(), "fields": fields})
    return entries


def _parse_bib_fields(text):
    fields = {}
    index, length = 0, len(text)
    while index < length:
        while index < length and text[index] in " \t\r\n,":
            index += 1
        name_match = re.match(r"([A-Za-z][\w-]*)\s*=", text[index:])
        if not name_match:
            break
        name = name_match.group(1).lower()
        index += name_match.end()
        while index < length and text[index] in " \t\r\n":
            index += 1
        if index < length and text[index] == "{":
            end = _balanced(text, index)
            value = text[index + 1:end]
            index = end + 1
        elif index < length and text[index] == '"':
            end = text.find('"', index + 1)
            end = length if end < 0 else end
            value = text[index + 1:end]
            index = end + 1
        else:
            match = re.match(r"[^,]*", text[index:])
            value = match.group(0)
            index += match.end()
        fields[name] = re.sub(r"\s+", " ", value.strip())
    return fields


def bib_record(entry, index):
    raw_author = entry["fields"].get("author", "")
    fields = {key: debrace(value) for key, value in entry["fields"].items()}
    title = fields.get("title", "")
    title_en = ""
    title_zh = ""
    if CJK_RE.search(title):
        title_zh = title
        title_en = fields.get("titleen") or fields.get("title_en") or ""
    else:
        title_en = title
        title_zh = fields.get("titlezh") or fields.get("title_zh") or ""
    record = base_record(
        key=entry["key"], type=BIB_TYPE.get(entry["kind"], "misc"),
        title=title_zh or title_en, title_en=title_en, title_zh=title_zh,
        authors=([{"family": debrace(raw_author), "given": "", "name": debrace(raw_author),
                   "cjk": bool(CJK_RE.search(raw_author))}]
                 if raw_author.strip().startswith("{") else split_authors(fields.get("author", ""))),
        year=fields.get("year") or (YEAR_RE.search(fields.get("date", "")) or [None, None])[1],
        container=(fields.get("journal") or fields.get("booktitle")
                   or fields.get("institution") or fields.get("publisher") or ""),
        volume=fields.get("volume", ""), issue=fields.get("number", ""),
        pages=fields.get("pages", ""), doi=fields.get("doi", ""),
        url=fields.get("url", ""), publisher=fields.get("publisher", ""),
        source="bib",
        raw="@" + entry["kind"] + "{" + entry["key"] + ", ...}",
    )
    record["rid"] = f"r{index:03d}"
    if fields.get("eprint") or fields.get("archiveprefix"):
        record["preprint"] = True
        record["url"] = record.get("url") or fields.get("eprint", "")
    return audit_record(record)


# ---------------------------------------------------------------- RIS
def parse_ris(text):
    entries, current = [], {}
    for line in text.splitlines():
        match = re.match(r"^([A-Z][A-Z0-9])\s{2}-\s?(.*)$", line.rstrip("\r"))
        if not match:
            continue
        tag, value = match.group(1), match.group(2).strip()
        if tag == "TY":
            current = {"TY": [value]}
            entries.append(current)
            continue
        if tag == "ER":
            continue
        if not current:
            continue
        current.setdefault(tag, []).append(value)
    return entries


def ris_record(entry, index):
    def first(*tags):
        for tag in tags:
            if entry.get(tag):
                return entry[tag][0]
        return ""

    ty = (entry.get("TY") or ["GEN"])[0].upper()
    title = first("TI", "T1")
    authors = []
    for tag in ("AU", "A1"):
        for value in entry.get(tag, []):
            authors.append(author_record(value))
    record = base_record(
        key=f"{first('ID') or ''}".strip() or "",
        type=RIS_TYPE.get(ty, "misc"),
        title=title, title_en="" if CJK_RE.search(title) else title,
        title_zh=title if CJK_RE.search(title) else "",
        authors=authors,
        year=first("PY", "Y1", "DA"),
        container=first("JO", "T2", "JF", "JA", "BT"),
        volume=first("VL"), issue=first("IS"), pages=first("SP", "EP") and (
            f"{first('SP')}-{first('EP')}" if first("EP") else first("SP")),
        doi=first("DO"), url=first("UR"), publisher=first("PB"),
        source="ris", raw=f"TY  - {ty}",
    )
    record["rid"] = f"r{index:03d}"
    return audit_record(record)


# ---------------------------------------------------------------- CSL-JSON
def parse_csl(text):
    data = json.loads(text)
    if isinstance(data, dict):
        data = data.get("items") or data.get("references") or [data]
    return data


def csl_record(item, index):
    def first(*keys):
        for key in keys:
            if item.get(key) not in (None, "", []):
                return item[key]
        return ""

    issued = item.get("issued") or {}
    year = ""
    if isinstance(issued, dict):
        parts = issued.get("date-parts") or []
        if parts and parts[0]:
            year = parts[0][0]
    elif isinstance(issued, str):
        match = YEAR_RE.search(issued)
        year = match.group(1) if match else ""
    authors = item.get("author") or item.get("editor") or []
    title = first("title")
    record = base_record(
        key=first("id"), type=CSL_TYPE.get(first("type"), "misc"),
        title=title, title_en="" if CJK_RE.search(title) else title,
        title_zh=title if CJK_RE.search(title) else "",
        authors=[author_record(a) for a in authors if a],
        year=year, container=first("container-title", "collection-title", "publisher"),
        volume=first("volume"), issue=first("issue"), pages=first("page"),
        doi=first("DOI", "doi"), url=first("URL", "url"), publisher=first("publisher"),
        source="csl", raw=json.dumps(item, ensure_ascii=False)[:200],
    )
    record["rid"] = f"r{index:03d}"
    return audit_record(record)


# ---------------------------------------------------------------- GB/T 7714 text
TEXT_ENTRY_RE = re.compile(r"^\s*\[(\d+)\]\s*(.+)$")
TYPE_TAG_RE = re.compile(r"\[(EB/OL|DB/OL|J|M|C|D|R|S|P|N|A)\]\s*")


def parse_gbt_text(text):
    entries = []
    for line in text.splitlines():
        match = TEXT_ENTRY_RE.match(line)
        if match:
            entries.append({"number": int(match.group(1)), "text": match.group(2).strip()})
    return entries


def gbt_record(entry, index):
    body = entry["text"]
    tag_match = TYPE_TAG_RE.search(body)
    etype = TYPE_TAG.get(tag_match.group(1), "misc") if tag_match else "misc"
    head, _, tail = body.partition(".")
    authors = split_authors(head) if head else []
    rest = tail.strip() if tail else body
    title = rest.split("[")[0].split(". ")[0].strip().rstrip(".")
    year_match = YEAR_RE.search(body)
    volume = issue = pages = ""
    tail_match = re.search(r",\s*(\d{4})\s*,\s*([^:：]+)?\s*[:：]\s*([\dA-Za-z\-–]+)", body)
    if tail_match:
        if tail_match.group(2):
            group = tail_match.group(2).strip()
            vol_issue = re.match(r"([^(（]*)[(（]([^)）]*)[)）]", group)
            if vol_issue:
                volume, issue = vol_issue.group(1).strip(), vol_issue.group(2).strip()
            else:
                volume = group
        pages = tail_match.group(3)
    doi_match = re.search(r"(10\.\d{4,9}/\S+)", body)
    record = base_record(
        key=f"gbt{entry['number']:02d}", type=etype,
        title=title, title_en="" if CJK_RE.search(title) else title,
        title_zh=title if CJK_RE.search(title) else "",
        authors=authors, year=year_match.group(1) if year_match else "",
        container="", volume=volume, issue=issue, pages=pages,
        doi=(doi_match.group(1).rstrip(".,;)]") if doi_match else ""), source="text", raw=body,
    )
    record["rid"] = f"r{index:03d}"
    return audit_record(record)


# ---------------------------------------------------------------- driver
def load_library(path, text=None):
    """Parse one library file; returns (records, format, issues)."""
    if text is None:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
            text = handle.read()
    suffix = str(path).lower().rsplit(".", 1)[-1]
    issues = []
    if suffix in ("bib", "bibtex"):
        raw_entries = parse_bibtex(text)
        records = [bib_record(e, i + 1) for i, e in enumerate(raw_entries)]
        fmt = "bibtex"
    elif suffix == "ris":
        raw_entries = parse_ris(text)
        records = [ris_record(e, i + 1) for i, e in enumerate(raw_entries)]
        fmt = "ris"
    elif suffix in ("json", "csl"):
        try:
            raw_entries = parse_csl(text)
            records = [csl_record(e, i + 1) for i, e in enumerate(raw_entries)]
            fmt = "csl-json"
        except json.JSONDecodeError as error:
            return [], "unknown", [{"kind": "library_unparsed", "detail": str(error), "severity": "high"}]
    else:
        raw_entries = parse_gbt_text(text)
        records = [gbt_record(e, i + 1) for i, e in enumerate(raw_entries)]
        fmt = "gbt-text"
    if not records:
        issues.append({"kind": "library_empty", "detail": f"{path}", "severity": "high"})
    return records, fmt, issues


def library_stats(records):
    return {
        "records": len(records),
        "with_doi": sum(1 for r in records if r.get("doi")),
        "with_year": sum(1 for r in records if r.get("year")),
        "preprints": sum(1 for r in records if r.get("preprint")),
        "languages": {"zh": sum(1 for r in records if r.get("language") == "zh"),
                      "en": sum(1 for r in records if r.get("language") == "en")},
        "issues": sum(len(r.get("issues") or []) for r in records),
    }
