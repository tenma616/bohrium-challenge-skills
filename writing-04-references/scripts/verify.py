"""Verify sources and claim-to-source consistency.

Two independent questions are answered here:

*   Does every cited work exist and carry coherent metadata?  (structural checks, optional DOI
    resolution — an offline run says so instead of pretending the DOI was resolved.)
*   Does the sentence that carries the citation actually talk about that work?  (lexical support
    with a transparent score, plus polarity hints.)
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

import manuscript as ms
from library import DOI_RE

STOP = set("the of and for with from that this these those study results method using based paper "
           "article we our they their it is are was were be been has have had not can may also "
           "研究 方法 结果 分析 本文 我们 以及 通过 进行 表明".split())

POLARITY_POSITIVE = re.compile(r"\b(?:sufficient|improve[sd]?|reduce[sd]?|accurate|effective|better|"
                               r"outperform[s]?|enhance[sd]?|validat\w*)\b", re.I)
POLARITY_NEGATIVE = re.compile(r"\b(?:insufficient|fail\w*|worse|inaccurate|contradict\w*|"
                               r"do(?:es)? not|did not|no significant|cannot|unable)\b", re.I)
CLAIM_WORD_RE = re.compile(r"[A-Za-z][A-Za-z\-]{2,}|[\u3400-\u9fff]{2,}")


def terms(text):
    return {word.lower() for word in CLAIM_WORD_RE.findall(text or "") if word.lower() not in STOP}


def support_score(sentence, work):
    """0..1 lexical support of a sentence by a work's title/venue, plus the shared terms."""
    sentence_terms = terms(sentence)
    work_terms = terms(f"{work.get('title','')} {work.get('container','')} {work.get('publisher','')}")
    if not sentence_terms or not work_terms:
        return 0.0, []
    shared = set(sentence_terms & work_terms)
    for term in sentence_terms - shared:
        if len(term) < 4:
            continue
        if any(len(other) >= 4 and (term in other or other in term) for other in work_terms):
            shared.add(term)
    coverage = len(shared) / max(1, min(len(work_terms), 8))
    return min(1.0, coverage), sorted(shared)


def classify_support(score, shared):
    if score >= 0.34 or len(shared) >= 3:
        return "supported"
    if score >= 0.15 or len(shared) >= 1:
        return "weakly_supported"
    return "unsupported"


def doi_check(doi, online=False, timeout=5.0):
    """Structural check always; resolution only when asked and reachable."""
    if not doi:
        return {"status": "missing", "detail": "no DOI in record"}
    if not DOI_RE.match(doi):
        return {"status": "malformed", "detail": doi}
    if not online:
        return {"status": "not_resolved_offline", "detail": "structure ok; resolution not attempted"}
    url = f"https://doi.org/api/handles/{doi}"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
        return {"status": "resolved" if payload.get("responseCode") == 1 else "unknown_handle",
                "detail": f"responseCode={payload.get('responseCode')}"}
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as error:
        return {"status": "unresolved", "detail": f"{type(error).__name__}: {error}"[:200]}


def run(parsed, resolved, works_by_id, online=False, max_issues=400):
    """Return per-sentence verdicts plus an issues list."""
    issues = []
    by_sid = {}
    for item in resolved:
        by_sid.setdefault(item["sid"], []).append(item)

    doi_status = {}
    for work_id, work in works_by_id.items():
        doi_status[work_id] = doi_check(work.get("doi"), online=online)
        result = doi_status[work_id]
        if result["status"] in ("malformed",):
            issues.append({"kind": "doi_malformed", "work_id": work_id, "detail": result["detail"],
                           "severity": "high"})
        elif result["status"] == "unresolved":
            issues.append({"kind": "doi_unresolved", "work_id": work_id, "detail": result["detail"],
                           "severity": "high"})
        elif result["status"] == "missing":
            issues.append({"kind": "doi_missing", "work_id": work_id,
                           "detail": work.get("title"), "severity": "low"})
        if not work.get("year"):
            issues.append({"kind": "year_missing", "work_id": work_id, "severity": "medium"})
        if not work.get("authors"):
            issues.append({"kind": "authors_missing", "work_id": work_id, "severity": "medium"})

    verdicts = []
    for sentence in parsed["sentences"]:
        items = by_sid.get(sentence["sid"], [])
        work_ids = [work_id for item in items for work_id in item["work_ids"]]
        if not work_ids:
            if sentence["needs_support"]:
                verdicts.append({"sid": sentence["sid"], "section": sentence["section"],
                                 "status": "no_citation", "reasons": sentence["support_reasons"],
                                 "text": sentence["text"][:240], "work_ids": [], "score": 0.0,
                                 "shared_terms": []})
                issues.append({"kind": "claim_without_citation", "sid": sentence["sid"],
                               "detail": sentence["text"][:120],
                               "reasons": sentence["support_reasons"], "severity": "medium"})
            continue
        best = None
        for work_id in work_ids:
            work = works_by_id.get(work_id) or {}
            score, shared = support_score(sentence["text"], work)
            candidate = {"work_id": work_id, "score": round(score, 3), "shared_terms": shared,
                         "title": work.get("title")}
            if best is None or candidate["score"] > best["score"]:
                best = candidate
        status = classify_support(best["score"], best["shared_terms"])
        polarity = "none"
        if status == "supported" and POLARITY_NEGATIVE.search(sentence["text"]):
            title = works_by_id.get(best["work_id"], {}).get("title") or ""
            if POLARITY_POSITIVE.search(title):
                polarity = "possible_polarity_mismatch"
                issues.append({"kind": "polarity_mismatch", "sid": sentence["sid"],
                               "detail": sentence["text"][:120], "severity": "low"})
        if status == "unsupported":
            issues.append({"kind": "citation_not_supporting_claim", "sid": sentence["sid"],
                           "work_id": best["work_id"], "detail": sentence["text"][:120],
                           "severity": "high"})
        verdicts.append({"sid": sentence["sid"], "section": sentence["section"], "status": status,
                         "text": sentence["text"][:240], "work_ids": work_ids,
                         "score": best["score"], "shared_terms": best["shared_terms"],
                         "polarity": polarity})

    counts = {}
    for verdict in verdicts:
        counts[verdict["status"]] = counts.get(verdict["status"], 0) + 1
    cited = [v for v in verdicts if v["status"] != "no_citation"]
    supported = counts.get("supported", 0)
    summary = {
        "sentences": len(verdicts),
        "cited_sentences": len(cited),
        "supported": supported,
        "weakly_supported": counts.get("weakly_supported", 0),
        "unsupported": counts.get("unsupported", 0),
        "no_citation": counts.get("no_citation", 0),
        "support_rate": round(supported / len(cited), 3) if cited else 0.0,
        "doi_resolved": sum(1 for s in doi_status.values() if s["status"] == "resolved"),
        "doi_unresolved": sum(1 for s in doi_status.values() if s["status"] == "unresolved"),
        "doi_not_checked": sum(1 for s in doi_status.values()
                               if s["status"] in ("not_resolved_offline", "missing")),
        "issues": len(issues),
        "online": bool(online),
    }
    return {"summary": summary, "verdicts": verdicts, "doi": doi_status,
            "issues": issues[:max_issues]}
