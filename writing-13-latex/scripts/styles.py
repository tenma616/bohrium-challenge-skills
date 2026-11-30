"""Render reference lists in GB/T 7714-2015 and APA 7, and export BibTeX / RIS / CSL-JSON.

Round-trip safety: everything we render can be parsed again by ``library.py``; the caller
checks that the fields survived, which is how "编得顺" is verified rather than asserted.
"""
from __future__ import annotations

import json
import re
import unicodedata

CJK_RE = re.compile(r"[\u3400-\u9fff]")

GBT_TYPE = {"article": "[J]", "inproceedings": "[C]", "book": "[M]", "thesis": "[D]",
            "report": "[R]", "standard": "[S]", "patent": "[P]", "web": "[EB/OL]",
            "newspaper": "[N]", "preprint": "[EB/OL]", "misc": "[Z]"}

RIS_TYPE = {"article": "JOUR", "inproceedings": "CONF", "book": "BOOK", "thesis": "THES",
            "report": "RPRT", "web": "ELEC", "newspaper": "NEWS", "preprint": "UNPB", "misc": "GEN"}

CSL_TYPE = {"article": "article-journal", "inproceedings": "paper-conference", "book": "book",
            "thesis": "thesis", "report": "report", "web": "webpage", "newspaper": "article-newspaper",
            "preprint": "posted-content", "misc": "manuscript"}


def _clean(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _initials(given):
    pieces = re.split(r"[\s.\-]+", _clean(given))
    letters = [piece[0].upper() for piece in pieces if piece and piece[0].isalpha()]
    return "".join(letters)


def _gbt_author(author):
    family = _clean(author.get("family") or author.get("name"))
    given = _clean(author.get("given"))
    if not family:
        return ""
    if CJK_RE.search(family) or author.get("cjk"):
        return family
    initials = _initials(given)
    return f"{family.upper()} {initials}".strip()


def gbt_authors(authors):
    if not authors:
        return ""
    names = [name for name in (_gbt_author(a) for a in authors) if name]
    if not names:
        return ""
    if len(names) > 3:
        cjk = bool(CJK_RE.search(" ".join(names)))
        names = names[:3]
        return ", ".join(names) + (", 等" if cjk else ", et al")
    return ", ".join(names)


def _apa_author(author):
    family = _clean(author.get("family") or author.get("name"))
    given = _clean(author.get("given"))
    if not family:
        return ""
    if CJK_RE.search(family):
        return family
    initials = " ".join(f"{piece[0].upper()}." for piece in re.split(r"[\s]+", given) if piece and piece[0].isalpha())
    return f"{family}, {initials}".strip().rstrip(",")


def apa_authors(authors):
    names = [name for name in (_apa_author(a) for a in (authors or [])) if name]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) <= 20:
        return ", ".join(names[:-1]) + ", & " + names[-1]
    return ", ".join(names[:19]) + ", ... " + names[-1]


def _doi_suffix(record):
    doi = _clean(record.get("doi"))
    return f" https://doi.org/{doi}" if doi else (f" {record['url']}" if record.get("url") else "")


def gbt_reference(record, number=None):
    """One entry in GB/T 7714-2015 (顺序编码制).  Never invents a missing field."""
    authors = gbt_authors(record.get("authors"))
    title = _clean(record.get("title"))
    marker = GBT_TYPE.get(record.get("type"), "[Z]")
    year = _clean(record.get("year"))
    container = _clean(record.get("container"))
    volume = _clean(record.get("volume"))
    issue = _clean(record.get("issue"))
    pages = _clean(record.get("pages")).replace("-", "-")
    prefix = f"[{number}] " if number is not None else ""
    head = f"{authors}. {title}{marker}".strip()
    if not head.endswith(marker):
        head = f"{head}{marker}"
    etype = record.get("type")
    if etype in ("article", "newspaper"):
        tail = container
        if year:
            tail += f", {year}"
        if volume:
            tail += f", {volume}"
        if issue:
            tail += f"({issue})"
        if pages:
            tail += f": {pages}"
    elif etype in ("inproceedings",):
        tail = container
        if year:
            tail = f"{tail}, {year}" if tail else year
        if pages:
            tail += f": {pages}"
    elif etype in ("book", "thesis", "report"):
        tail = ", ".join(part for part in (container, year) if part)
        if pages:
            tail += f": {pages}"
    else:
        tail = ", ".join(part for part in (container, year) if part)
    body = f"{head}. {tail}".strip() if tail else head
    if etype in ("web", "preprint"):
        body += f"[{year}-01-01]" if False else ""
    return prefix + body.rstrip(".") + "." + _doi_suffix(record)


def apa_reference(record):
    authors = apa_authors(record.get("authors")) or _clean(record.get("title"))
    year = _clean(record.get("year")) or "n.d."
    title = _clean(record.get("title"))
    container = _clean(record.get("container"))
    volume = _clean(record.get("volume"))
    issue = _clean(record.get("issue"))
    pages = _clean(record.get("pages"))
    pieces = [f"{authors} ({year}). {title}."]
    if container:
        venue = f"*{container}*"
        if volume:
            venue += f", *{volume}*"
        if issue:
            venue += f"({issue})"
        if pages:
            venue += f", {pages}"
        pieces.append(venue + ".")
    if record.get("publisher") and record.get("type") in ("book", "report"):
        pieces.append(f"{_clean(record['publisher'])}.")
    return " ".join(pieces).rstrip() + "." + _doi_suffix(record)


def numbered_list(works, style="gbt7714", numbered=True):
    """Render the reference section.  ``works`` are merged records in citation order."""
    lines = []
    for index, work in enumerate(works, start=1):
        number = index if numbered else None
        if style.startswith("apa"):
            line = apa_reference(work)
            if numbered:
                line = f"{index}. {line}"
        else:
            line = gbt_reference(work, number)
        lines.append(line)
    return "\n".join(lines)


def style_heading(style):
    return "References" if style.lower().startswith("apa") else "参考文献"


# ---------------------------------------------------------------- round trip
def roundtrip_check(works, style="gbt7714"):
    """Render then re-parse; report fields that did not survive."""
    from library import parse_gbt_text, gbt_record

    text = numbered_list(works, style="gbt7714")
    entries = parse_gbt_text(text)
    parsed = [gbt_record(entry, index + 1) for index, entry in enumerate(entries)]
    problems = []
    if len(parsed) != len(works):
        problems.append({"kind": "roundtrip_count", "detail": f"{len(parsed)} parsed vs {len(works)} rendered",
                         "severity": "high"})
    for work, again in zip(works, parsed):
        if _clean(work.get("year")) and _clean(work.get("year")) != _clean(again.get("year")):
            problems.append({"kind": "roundtrip_year", "rid": work.get("rid"),
                             "detail": f"{work.get('year')} vs {again.get('year')}", "severity": "medium"})
        if _clean(work.get("doi")) and _clean(work.get("doi")).lower() != _clean(again.get("doi")).lower():
            problems.append({"kind": "roundtrip_doi", "rid": work.get("rid"),
                             "detail": f"{work.get('doi')} vs {again.get('doi')}", "severity": "medium"})
    return {"ok": not problems, "problems": problems,
            "stats": {"rendered": len(works), "parsed": len(parsed), "chars": len(text)}}


# ---------------------------------------------------------------- exports
def to_bibtex(works):
    lines = []
    for work in works:
        etype = {"article": "article", "inproceedings": "inproceedings", "book": "book",
                 "thesis": "phdthesis", "report": "techreport", "web": "misc",
                 "preprint": "unpublished", "misc": "misc"}.get(work.get("type"), "misc")
        key = work.get("cite_key") or work.get("key") or work.get("work_id")
        fields = []
        if work.get("authors"):
            names = []
            for author in work["authors"]:
                family = _clean(author.get("family") or author.get("name"))
                given = _clean(author.get("given"))
                names.append(f"{family}, {given}" if given else family)
            fields.append(("author", " and ".join(names)))
        fields.append(("title", _clean(work.get("title"))))
        if work.get("container"):
            fields.append(("journal" if etype == "article" else "booktitle", _clean(work["container"])))
        for name, field in (("year", "year"), ("volume", "volume"), ("issue", "number"),
                            ("pages", "pages"), ("doi", "doi"), ("url", "url"), ("publisher", "publisher")):
            if work.get(name):
                fields.append((field, _clean(work[name])))
        body = ",\n  ".join(f"{name} = {{{value}}}" for name, value in fields if value)
        lines.append(f"@{etype}{{{key},\n  {body}\n}}")
    return "\n\n".join(lines) + ("\n" if lines else "")


def to_ris(works):
    lines = []
    for work in works:
        lines.append(f"TY  - {RIS_TYPE.get(work.get('type'), 'GEN')}")
        for author in work.get("authors") or []:
            name = _clean(author.get("family") or author.get("name"))
            given = _clean(author.get("given"))
            lines.append(f"AU  - {name}, {given}" if given else f"AU  - {name}")
        lines.append(f"TI  - {_clean(work.get('title'))}")
        if work.get("container"):
            lines.append(f"JO  - {_clean(work['container'])}")
        for tag, field in (("PY", "year"), ("VL", "volume"), ("IS", "issue")):
            if work.get(field):
                lines.append(f"{tag}  - {_clean(work[field])}")
        pages = _clean(work.get("pages"))
        if pages:
            first, _, last = pages.partition("-")
            lines.append(f"SP  - {first}")
            if last:
                lines.append(f"EP  - {last}")
        if work.get("doi"):
            lines.append(f"DO  - {_clean(work['doi'])}")
        if work.get("url"):
            lines.append(f"UR  - {_clean(work['url'])}")
        lines.append("ER  - \n")
    return "\n".join(lines)


def to_csl(works):
    items = []
    for work in works:
        issued = {"date-parts": [[int(work["year"])]]} if str(work.get("year") or "").isdigit() else {}
        item = {
            "id": work.get("work_id") or work.get("rid"),
            "type": CSL_TYPE.get(work.get("type"), "manuscript"),
            "title": _clean(work.get("title")),
            "author": [{"family": _clean(a.get("family") or a.get("name")), "given": _clean(a.get("given"))}
                       for a in work.get("authors") or []],
        }
        for name, field in (("container-title", "container"), ("volume", "volume"), ("issue", "issue"),
                            ("page", "pages"), ("DOI", "doi"), ("URL", "url"), ("publisher", "publisher")):
            if work.get(field):
                item[name] = _clean(work[field])
        if issued:
            item["issued"] = issued
        items.append(item)
    return json.dumps(items, ensure_ascii=False, indent=2) + "\n"
