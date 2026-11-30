"""Deterministic verification of extracted claims.

Three properties are checked without asking a model anything:

  * traceability  - the evidence quote really occurs in the unit it claims to come
                    from, and we can point at character offsets inside that unit;
  * faithfulness  - numbers in the claim exist in the quote, hedges are not
                    dropped, the quote is not a paraphrase;
  * atomicity     - one claim states one relation, not a compound of two.

Every failure becomes an issue with a severity, an explanation and a stable kind
so downstream code (and the reviewer) can act on it.
"""

import re
import unicodedata

from docmodel import normalise

CJK = re.compile(r"[\u3400-\u9fff]")
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\-]+")

RELATIONS = {
    "causes", "correlates_with", "increases", "decreases", "is_associated_with",
    "enables", "inhibits", "predicts", "measures", "defines", "requires",
    "supports", "outperforms",
}

STRONG_HEDGES = (
    "may", "might", "could", "suggest", "suggests", "appear", "appears",
    "likely", "probably", "possibly", "seem", "seems", "tend", "tends",
    "possibly", "presumably", "可能", "或许", "也许", "提示", "初步", "倾向于",
    "尚不", "据估计", "似乎", "有待",
)

WEAK_HEDGES = ("can", "approximately", "about", "up to", "大约", "约", "往往")

STOPWORDS = set("""
a an the and or but if then than that this these those of in on at to for from with
without by as is are was were be been being it its they them their we our you your
he she his her not no do does did done have has had can could may might will would
shall should must more most less least such other some any each both same very much
into over under between within after before during while where which who whom whose
also however therefore thus hence because due result results study paper work
""".split())

CJK_STOP = ("的", "了", "和", "与", "在", "是", "为", "对", "也", "都", "而", "及", "或", "本研究", "本文")


def norm_text(text):
    """Aggressive form used only for substring matching, never for display."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u00ad", "").replace("\u2010", "-").replace("\u2011", "-")
    text = text.replace("\u2013", "-").replace("\u2014", "-")
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def content_words(text):
    words = {w.lower() for w in WORD_RE.findall(text or "")}
    words = {w for w in words if len(w) > 2 and w not in STOPWORDS}
    cjk = {ch for ch in (text or "") if CJK.match(ch) and ch not in CJK_STOP}
    return words | cjk


def unit_index(units):
    index = {}
    for unit in units:
        index[unit["unit_id"]] = {
            "text": normalize_unit_text(unit),
            "page": unit.get("page"),
            "pages": unit.get("pages") or [unit.get("page")],
            "section": " > ".join(str(x) for x in (unit.get("section") or [])),
            "spans": unit.get("spans") or [],
            "role": unit.get("role"),
            "block_id": ((unit.get("anchors") or [{}])[0] or {}).get("block_id")
                        or ((unit.get("spans") or [None])[0]),
        }
    return index


def normalize_unit_text(unit):
    """Whitespace-collapsed unit text: offsets are reported against this form."""
    return " ".join(normalise(unit.get("text") or "").split())


def _issue(kind, severity, detail, claim_id=None, **extra):
    issue = {"kind": kind, "severity": severity, "detail": detail}
    if claim_id:
        issue["claim_id"] = claim_id
    issue.update(extra)
    return issue


def locate_quote(quote, unit_text):
    """Return (start, end, exact) offsets of the quote inside the unit text."""
    if not quote or not unit_text:
        return None, None, False
    raw_quote = normalise(quote)
    if raw_quote and raw_quote in unit_text:
        start = unit_text.find(raw_quote)
        return start, start + len(raw_quote), True
    nq = norm_text(quote)
    nt = norm_text(unit_text)
    if nq and nq in nt:
        start = nt.find(nq)
        return start, start + len(nq), False
    return None, None, False


def check_evidence(claim, index):
    issues = []
    evidence = claim.get("evidence") or {}
    quote = evidence.get("quote") or ""
    unit_id = evidence.get("unit_id")
    unit = index.get(unit_id)
    if not quote:
        issues.append(_issue("missing_quote", "high", "claim has no evidence quote", claim["claim_id"]))
        return issues, {"verbatim": False, "offsets": None}
    if unit is None:
        issues.append(_issue("unknown_unit", "high", f"unit {unit_id!r} not found", claim["claim_id"]))
        return issues, {"verbatim": False, "offsets": None}
    start, end, exact = locate_quote(quote, unit["text"])
    result = {"verbatim": False, "offsets": None}
    if start is None:
        issues.append(_issue(
            "evidence_not_verbatim", "high",
            f"quote not found in {unit_id}: {quote[:80]!r}", claim["claim_id"],
        ))
        return issues, result
    result["verbatim"] = True
    result["offsets"] = {"char_start": start, "char_end": end}
    if not exact:
        issues.append(_issue(
            "offset_approximate", "low",
            "quote matched only after unicode/space normalisation", claim["claim_id"],
        ))
    # a quote much longer than the claim is usually a whole paragraph handed back
    if len(quote) > 400:
        issues.append(_issue("quote_too_broad", "medium",
                             f"evidence quote is {len(quote)} characters", claim["claim_id"]))
    overlap = content_words(claim.get("claim") or "")
    quote_words = content_words(quote)
    if overlap and quote_words:
        ratio = len(overlap & quote_words) / len(overlap)
        result["overlap"] = round(ratio, 3)
        if ratio < 0.45:
            issues.append(_issue("low_overlap", "medium",
                                 f"only {ratio:.0%} of claim content words appear in the quote",
                                 claim["claim_id"]))
    return issues, result


def check_numbers(claim):
    issues = []
    text = claim.get("claim") or ""
    quote = (claim.get("evidence") or {}).get("quote") or ""
    claim_nums = set(NUMBER_RE.findall(text))
    quote_nums = set(NUMBER_RE.findall(quote))
    missing = sorted(claim_nums - quote_nums)
    for num in missing:
        issues.append(_issue("number_unsupported", "high",
                             f"number {num} not present in the evidence quote", claim["claim_id"]))
    return issues


def _verb_count(text):
    from claims import CLAIM_VERBS, CJK_CLAIM
    low = text.lower()
    count = sum(1 for verb in CLAIM_VERBS if f" {verb} " in f" {low} ")
    count += sum(1 for verb in CJK_CLAIM if verb in text)
    return count


COMPOUND_MARKERS = (";", "；", " whereas ", " while ", " however ", " and also ",
                    "，同时", "；同时", "并且", "同时", "相比之下")


def check_atomicity(claim):
    issues = []
    text = claim.get("claim") or ""
    low = f" {text.lower()} "
    markers = [m for m in COMPOUND_MARKERS if m in low]
    if markers:
        issues.append(_issue("compound_assertion", "high",
                             "claim joins clauses with " + ", ".join(repr(m) for m in markers),
                             claim["claim_id"]))
    # "X and Y" where the second half starts a new verb phrase
    if " and " in low and _verb_count(text.split(" and ", 1)[1]) >= 1:
        issues.append(_issue("compound_assertion", "medium",
                             "second clause after 'and' carries its own verb", claim["claim_id"]))
    latin = len(WORD_RE.findall(text))
    cjk = len(CJK.findall(text))
    size = latin + cjk // 2
    if size > 45:
        issues.append(_issue("claim_too_long", "medium",
                             f"claim is about {size} tokens", claim["claim_id"]))
    return issues


def check_hedge(claim):
    issues = []
    quote = ((claim.get("evidence") or {}).get("quote") or "").lower()
    surface = " ".join([claim.get("claim") or "", str(claim.get("qualifiers") or "")]).lower()
    for hedge in STRONG_HEDGES:
        if hedge in quote and hedge not in surface:
            issues.append(_issue("hedge_dropped", "high",
                                 f"source uses {hedge!r} but the claim states it as fact",
                                 claim["claim_id"]))
            break
    for hedge in WEAK_HEDGES:
        if hedge in quote and hedge not in surface:
            issues.append(_issue("hedge_weakened", "low",
                                 f"source uses {hedge!r}; claim omits it", claim["claim_id"]))
            break
    return issues


PRONOUNS = {"it", "this", "these", "those", "they", "them", "he", "she", "该", "其", "这", "此", "它", "他们"}


def check_terms(claim):
    issues = []
    subject = (claim.get("subject") or "").strip()
    obj = (claim.get("object") or "").strip()
    relation = (claim.get("relation") or "").strip()
    if relation and relation not in RELATIONS:
        issues.append(_issue("unknown_relation", "high",
                             f"relation {relation!r} is outside the controlled vocabulary",
                             claim["claim_id"]))
    if not relation:
        issues.append(_issue("missing_relation", "high", "claim has no relation", claim["claim_id"]))
    for name, value in (("subject", subject), ("object", obj)):
        if not value:
            issues.append(_issue(f"missing_{name}", "medium", f"claim has no {name}", claim["claim_id"]))
        elif norm_text(value) in PRONOUNS:
            issues.append(_issue("vague_subject" if name == "subject" else "vague_object", "high",
                                 f"{name} is a bare pronoun {value!r}", claim["claim_id"]))
        elif len(value) > 300:
            issues.append(_issue(f"{name}_too_long", "low",
                                 f"{name} is {len(value)} characters", claim["claim_id"]))
    return issues


def _dedupe_key(claim):
    return (
        norm_text(claim.get("subject") or ""),
        claim.get("relation") or "",
        norm_text(claim.get("object") or ""),
    )


def check_collection(claims):
    issues = []
    seen = {}
    by_pair = {}
    for claim in claims:
        key = _dedupe_key(claim)
        if key in seen:
            issues.append(_issue("duplicate_assertion", "medium",
                                 f"same subject/relation/object as {seen[key]}", claim["claim_id"]))
        else:
            seen[key] = claim["claim_id"]
        by_pair.setdefault((key[0], key[2]), []).append(claim)
    for (subject, obj), group in by_pair.items():
        relations = {c.get("relation") for c in group if c.get("relation")}
        if subject and obj and {"increases", "decreases"} <= relations:
            ids = ", ".join(c["claim_id"] for c in group)
            for claim in group:
                issues.append(_issue("possible_conflict", "medium",
                                     f"{ids} claim both an increase and a decrease for "
                                     f"{subject!r} -> {obj!r}", claim["claim_id"]))
        numbers = {}
        for claim in group:
            found = tuple(sorted(NUMBER_RE.findall(claim.get("claim") or "")))
            if found and found not in numbers:
                numbers[found] = claim["claim_id"]
        if len(numbers) > 1:
            ids = ", ".join(numbers.values())
            for claim in group:
                issues.append(_issue("possible_conflict", "low",
                                     f"{ids} state different magnitudes for {subject!r} -> {obj!r}",
                                     claim["claim_id"]))
    return issues


def run(claims, index, candidate_unit_ids=None, threshold=0.8):
    """Verify every claim; return a QA summary plus the enriched claims."""
    all_issues = []
    verified = 0
    for claim in claims:
        evidence_issues, result = check_evidence(claim, index)
        claim["evidence"].update(result.get("offsets") or {})
        claim["evidence"]["verbatim"] = bool(result.get("verbatim"))
        if result.get("verbatim"):
            verified += 1
        all_issues.extend(evidence_issues)
        all_issues.extend(check_numbers(claim))
        all_issues.extend(check_atomicity(claim))
        all_issues.extend(check_hedge(claim))
        all_issues.extend(check_terms(claim))
    all_issues.extend(check_collection(claims))

    total = len(claims)
    by_severity, by_kind = {}, {}
    weight = {"high": 3.0, "medium": 1.0, "low": 0.4}
    penalty = 0.0
    for issue in all_issues:
        by_severity[issue["severity"]] = by_severity.get(issue["severity"], 0) + 1
        by_kind[issue["kind"]] = by_kind.get(issue["kind"], 0) + 1
        penalty += weight.get(issue["severity"], 1.0)

    covered = {c.get("evidence", {}).get("unit_id") for c in claims if c.get("evidence", {}).get("unit_id")}
    candidate_unit_ids = set(candidate_unit_ids or [])
    coverage = 1.0
    if candidate_unit_ids:
        coverage = len(covered & candidate_unit_ids) / len(candidate_unit_ids)

    compound = sum(1 for issue in all_issues if issue["kind"] == "compound_assertion" and issue["severity"] == "high")
    atomicity = 1.0 - (compound / total) if total else 0.0
    verbatim_rate = (verified / total) if total else 0.0
    score = 1.0 - (penalty / (3.0 * total)) if total else 0.0
    score *= 0.7 + 0.3 * coverage
    score = max(0.0, min(1.0, score))

    summary = {
        "claims": total,
        "verified_evidence": verified,
        "evidence_verbatim_rate": round(verbatim_rate, 3),
        "atomicity_rate": round(atomicity, 3),
        "coverage": round(coverage, 3),
        "candidate_units": len(candidate_unit_ids),
        "covered_units": len(covered),
        "issues": len(all_issues),
        "by_severity": by_severity,
        "by_kind": by_kind,
        "score": round(score, 3),
        "threshold": threshold,
        "passed": bool(total) and score >= threshold and verbatim_rate >= 0.9,
    }
    return summary, all_issues
