"""Paper-level provenance and Nanopublication graph construction.

The rule is that a reviewer must be able to walk every link by hand:

    assertion -> evidence span -> unit -> block -> page -> PDF (sha256)

so the metadata is deliberately literal and redundant rather than clever.
"""

import hashlib
import os
import re
import datetime

from docmodel import SKILL_VERSION, normalise, sha256_text
from trig import iri, lit, write_trig, write_nquads, hash_quads, trusty_like, roundtrip

XSD = "http://www.w3.org/2001/XMLSchema#"
NPV = "https://w3id.org/np/local/vocab#"
NP = "http://www.nanopub.org/nschema#"
RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
PROV = "http://www.w3.org/ns/prov#"
DCT = "http://purl.org/dc/terms/"
PAV = "http://purl.org/pav/"
NPX = "http://purl.org/nanopub/x/"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
FOAF = "http://xmlns.com/foaf/0.1/"

DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"<>]+")
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")
CJK = re.compile(r"[\u3400-\u9fff]")
LATIN = re.compile(r"[A-Za-z]")

AFFILIATION_WORDS = (
    "university", "institute", "department", "college", "school", "laboratory",
    "centre", "center", "academy", "faculty", "hospital", "corresponding",
    "大学", "学院", "研究所", "研究院", "实验室", "系", "中心", "医院",
)

NAME_SPLIT = re.compile(r"[,;，；、]")


def _block_texts(doc):
    pages = doc.get("pages") or []
    if not pages:
        return []
    blocks = sorted(pages[0].get("blocks") or [], key=lambda b: b.get("reading_index") or 0)
    return blocks


def _looks_like_name(chunk, allow_cjk=True):
    chunk = chunk.strip()
    if not chunk or len(chunk) > 60:
        return False
    low = chunk.lower()
    if any(word in low for word in AFFILIATION_WORDS):
        return False
    if "@" in chunk or any(ch.isdigit() for ch in chunk):
        return False
    if allow_cjk and 2 <= len(chunk) <= 4 and all(CJK.match(ch) for ch in chunk):
        return True
    tokens = chunk.split()
    if 2 <= len(tokens) <= 4 and all(t[:1].isupper() for t in tokens if t):
        return True
    return False


def extract_authors(doc):
    blocks = _block_texts(doc)
    if not blocks:
        return []
    title_index = None
    best_size = 0.0
    for i, block in enumerate(blocks):
        size = float(block.get("max_size") or block.get("median_size") or 0)
        if block.get("role") == "heading" and size >= best_size:
            best_size = size
            title_index = i
    start = (title_index + 1) if title_index is not None else 0
    authors = []
    for block in blocks[start:start + 4]:
        text = normalise(block.get("text") or "")
        if not text or len(text) > 300:
            continue
        if text.endswith((".", "。", "!", "?", "！", "？")) and len(text) > 120:
            break
        if re.search(r"(abstract|摘要|introduction|引言)", text, re.I):
            break
        for piece in NAME_SPLIT.split(text):
            piece = piece.strip(" .*†‡§¶")
            if _looks_like_name(piece):
                if piece not in authors:
                    authors.append(piece)
        if authors and len(authors) >= 2:
            break
    return authors[:12]


def detect_language(text):
    if not text:
        return "unknown"
    cjk = len(CJK.findall(text))
    latin = len(LATIN.findall(text))
    if cjk > 0 and latin > 0:
        return "zh" if cjk >= 0.25 * (cjk + latin) else "en"
    return "zh" if cjk else ("en" if latin else "unknown")


def _read_bytes(path):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return b""


def doc_meta(doc, path=None):
    """Metadata that the provenance chain hangs from."""
    pages = doc.get("pages") or []
    first_text = ""
    for page in pages[:1]:
        first_text = " ".join(
            normalise(b.get("text") or "") for b in sorted(
                page.get("blocks") or [], key=lambda b: b.get("reading_index") or 0)
        )
    title = doc.get("title") or (doc.get("meta") or {}).get("title") or ""
    authors = doc.get("authors") or extract_authors(doc)
    doi_match = DOI_RE.search(first_text + " " + (doc.get("meta") or {}).get("subject", ""))
    years = [int(m.group(0)) for m in YEAR_RE.finditer(first_text)]
    years = [y for y in years if 1900 <= y <= 2100]
    raw = _read_bytes(path) if path else b""
    body_text = " ".join(page.get("body_text") or "" for page in pages)
    return {
        "title": normalise(title),
        "authors": authors,
        "year": max(years) if years else None,
        "doi": doi_match.group(0).rstrip(".,;)") if doi_match else None,
        "pages": len(pages),
        "language": detect_language(body_text or first_text),
        "file_name": os.path.basename(path) if path else None,
        "file_sha256": hashlib.sha256(raw).hexdigest() if raw else None,
        "file_bytes": len(raw) if raw else None,
        "source_uri": ("file:///input/" + os.path.basename(path)) if path else None,
        "skill": "nanopub-claims",
        "skill_version": SKILL_VERSION,
    }


def attach_provenance(claim, index, meta, run=None):
    """Fill the provenance block of a claim and return it."""
    evidence = claim.setdefault("evidence", {})
    unit = index.get(evidence.get("unit_id")) or {}
    spans = unit.get("spans") or []
    block_id = unit.get("block_id")
    for span in spans:
        if isinstance(span, dict) and span.get("block_id"):
            block_id = span["block_id"]
            break
        if isinstance(span, str) and span:
            block_id = block_id or span
            break
    page = unit.get("page")
    claim["provenance"] = {
        "assertion_id": claim["claim_id"],
        "source": {
            "title": meta.get("title"),
            "authors": meta.get("authors") or [],
            "year": meta.get("year"),
            "doi": meta.get("doi"),
            "file_name": meta.get("file_name"),
            "file_sha256": meta.get("file_sha256"),
            "source_uri": meta.get("source_uri"),
        },
        "locator": {
            "unit_id": evidence.get("unit_id"),
            "block_id": block_id,
            "page": page,
            "pages": unit.get("pages"),
            "section": unit.get("section"),
            "role": unit.get("role"),
            "char_start": evidence.get("char_start"),
            "char_end": evidence.get("char_end"),
            "quote_sha256": sha256_text(evidence.get("quote") or ""),
        },
        "evidence_role": evidence.get("role") or "direct",
        "verbatim": bool(evidence.get("verbatim")),
        "run": run or {},
    }
    return claim["provenance"]


def assertion_quads(claim, meta):
    """Quads of the assertion graph only (this is what the nanopub id hashes)."""
    sub = f"https://w3id.org/np/local/tmp/{claim['claim_id']}/"
    A = NPV
    claim_node = sub + "claim"
    quads = [
        (claim_node, RDF_TYPE, iri(A + "AtomicAssertion"), sub + "assertion"),
        (claim_node, A + "claimText", lit(claim["claim"]), sub + "assertion"),
        (claim_node, A + "subject", lit(claim.get("subject") or ""), sub + "assertion"),
        (claim_node, A + "relation", iri(A + (claim.get("relation") or "unknown")), sub + "assertion"),
        (claim_node, A + "object", lit(claim.get("object") or ""), sub + "assertion"),
        (claim_node, A + "claimType", lit(claim.get("claim_type") or "empirical"), sub + "assertion"),
        (claim_node, A + "confidence", lit(claim.get("confidence", 0.0), XSD + "decimal"), sub + "assertion"),
    ]
    if claim.get("confidence_basis"):
        quads.append((claim_node, A + "confidenceBasis", lit(claim["confidence_basis"]), sub + "assertion"))
    for key in ("condition", "population", "setting", "magnitude", "direction", "timeframe"):
        value = (claim.get("qualifiers") or {}).get(key)
        if value:
            quads.append((claim_node, A + key, lit(value), sub + "assertion"))
    return quads, claim_node


def nanopub(claim, meta, created=None):
    """Build one four-graph nanopublication for a claim."""
    created = created or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert_quads, claim_node = assertion_quads(claim, meta)
    digest = hash_quads(assert_quads)
    np_uri = "https://w3id.org/np/local/" + digest[:16]
    trusty = trusty_like(digest)
    sub = np_uri + "/"
    A = NPV

    head = [
        (np_uri, RDF_TYPE, iri(NP + "Nanopublication"), sub + "Head"),
        (np_uri, NP + "hasAssertion", iri(sub + "assertion"), sub + "Head"),
        (np_uri, NP + "hasProvenance", iri(sub + "provenance"), sub + "Head"),
        (np_uri, NP + "hasPublicationInfo", iri(sub + "pubinfo"), sub + "Head"),
    ]
    local_assert = [(s.replace(f"https://w3id.org/np/local/tmp/{claim['claim_id']}/", sub), p, o, sub + "assertion")
                    for s, p, o, _g in assert_quads]

    locator = (claim.get("provenance") or {}).get("locator", {})
    evidence = claim.get("evidence") or {}
    source_uri = (claim.get("provenance") or {}).get("source", {}).get("source_uri") or "urn:source:unknown"
    ev_node = sub + "evidence"
    provenance = [
        (sub + "assertion", PROV + "wasDerivedFrom", iri(source_uri), sub + "provenance"),
        (sub + "assertion", PROV + "wasGeneratedBy", iri(sub + "activity"), sub + "provenance"),
        (sub + "assertion", A + "evidence", iri(ev_node), sub + "provenance"),
        (ev_node, RDF_TYPE, iri(A + "EvidenceSpan"), sub + "provenance"),
        (ev_node, A + "quote", lit(evidence.get("quote") or ""), sub + "provenance"),
        (ev_node, A + "unitId", lit(locator.get("unit_id") or ""), sub + "provenance"),
        (ev_node, A + "blockId", lit(locator.get("block_id") or ""), sub + "provenance"),
        (ev_node, A + "evidenceRole", lit(evidence.get("role") or "direct"), sub + "provenance"),
        (sub + "activity", RDF_TYPE, iri(A + "ExtractionRun"), sub + "provenance"),
        (sub + "activity", A + "skill", lit(meta.get("skill") or "nanopub-claims"), sub + "provenance"),
        (sub + "activity", A + "skillVersion", lit(meta.get("skill_version") or SKILL_VERSION), sub + "provenance"),
        (sub + "activity", A + "verbatimEvidence", lit("true" if evidence.get("verbatim") else "false"), sub + "provenance"),
    ]
    if locator.get("page") is not None:
        provenance.append((ev_node, A + "page", lit(locator["page"], XSD + "integer"), sub + "provenance"))
    for key, predicate in (("char_start", "charStart"), ("char_end", "charEnd")):
        if locator.get(key) is not None:
            provenance.append((ev_node, A + predicate, lit(locator[key], XSD + "integer"), sub + "provenance"))
    if locator.get("section"):
        provenance.append((ev_node, A + "section", lit(locator["section"]), sub + "provenance"))

    pubinfo = [
        (np_uri, RDF_TYPE, iri(NP + "Nanopublication"), sub + "pubinfo"),
        (np_uri, A + "trustyLike", lit(trusty), sub + "pubinfo"),
        (np_uri, A + "assertionHash", lit(digest), sub + "pubinfo"),
        (np_uri, DCT + "created", lit(created, XSD + "dateTime"), sub + "pubinfo"),
        (np_uri, DCT + "license", iri("https://creativecommons.org/licenses/by/4.0/"), sub + "pubinfo"),
        (np_uri, NPX + "hasNanopubType", iri(A + "AtomicAssertion"), sub + "pubinfo"),
        (np_uri, RDFS + "label", lit(claim["claim"][:200]), sub + "pubinfo"),
        (np_uri, A + "sourceTitle", lit(meta.get("title") or ""), sub + "pubinfo"),
        (np_uri, PAV + "authoredBy", iri(sub + "operator"), sub + "pubinfo"),
        (sub + "operator", RDF_TYPE, iri(FOAF + "Agent"), sub + "pubinfo"),
        (sub + "operator", RDFS + "label", lit("nanopub-claims skill run"), sub + "pubinfo"),
    ]
    if meta.get("year"):
        pubinfo.append((np_uri, A + "sourceYear", lit(meta["year"], XSD + "integer"), sub + "pubinfo"))
    if meta.get("doi"):
        pubinfo.append((np_uri, A + "sourceDoi", lit(meta["doi"]), sub + "pubinfo"))
    for i, author in enumerate((meta.get("authors") or [])[:12], start=1):
        node = sub + f"author{i}"
        pubinfo.append((node, RDF_TYPE, iri(FOAF + "Person"), sub + "pubinfo"))
        pubinfo.append((node, FOAF + "name", lit(author), sub + "pubinfo"))
        pubinfo.append((np_uri, DCT + "creator", iri(node), sub + "pubinfo"))

    quads = head + local_assert + provenance + pubinfo
    graphs = [sub + "Head", sub + "assertion", sub + "provenance", sub + "pubinfo"]
    info = {
        "np_uri": np_uri,
        "np_hash": digest,
        "trusty_like": trusty,
        "quads": len(quads),
        "assertion_quads": len(local_assert),
    }
    return quads, graphs, info


def build_all(claims, meta, created=None):
    """All quads for all claims, plus per-claim info and a round-trip check."""
    quads, graphs, infos = [], [], []
    for claim in claims:
        cq, cg, info = nanopub(claim, meta, created=created)
        quads.extend(cq)
        graphs.extend([g for g in cg if g not in graphs])
        infos.append(info)
        claim["nanopub"] = info
    ok, rt = roundtrip(quads, graph_order=graphs)
    trig_text = write_trig(quads, graph_order=graphs)
    nq_text = write_nquads(quads)
    return {
        "quads": quads,
        "graphs": graphs,
        "infos": infos,
        "trig": trig_text,
        "nquads": nq_text,
        "roundtrip": rt,
        "roundtrip_ok": ok,
        "doc_hash": hash_quads(quads),
    }
