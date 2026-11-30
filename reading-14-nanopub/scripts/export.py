"""Assemble the deliverables: result.json, human-readable indexes, TriG export."""

import datetime
import os

from docmodel import find_contract, contract_field_names, normalise, write_json, write_text

try:  # figures are optional: a failure must never stop result.json from being written
    import render as render_mod
except Exception:  # pragma: no cover - defensive
    render_mod = None

import report as report_mod

DEFAULT_LICENSE = "https://creativecommons.org/licenses/by/4.0/"


def _claim_public(claim):
    return {
        "claim_id": claim.get("claim_id"),
        "claim": claim.get("claim"),
        "subject": claim.get("subject"),
        "relation": claim.get("relation"),
        "object": claim.get("object"),
        "claim_type": claim.get("claim_type"),
        "qualifiers": claim.get("qualifiers") or {},
        "evidence": claim.get("evidence") or {},
        "confidence": claim.get("confidence"),
        "confidence_basis": claim.get("confidence_basis"),
        "uncertainty": claim.get("uncertainty") or [],
        "provenance": claim.get("provenance") or {},
        "nanopub": claim.get("nanopub") or {},
        "chunk_id": claim.get("chunk_id"),
    }


def build_result(case, doc_meta, claims, qa, tri, contract, task_text="", paths=None,
                 chunks=None):
    mode, spec = contract
    public_claims = [_claim_public(c) for c in claims]
    evidence = [c["evidence"] for c in public_claims]
    sources = [c["provenance"].get("source") for c in public_claims if c.get("provenance")]
    deduped_sources = []
    for source in sources:
        if source and source not in deduped_sources:
            deduped_sources.append(source)

    uncertainty = []
    for claim in claims:
        for item in claim.get("uncertainty") or []:
            uncertainty.append({"claim_id": claim.get("claim_id"), "note": item})
    for issue in qa.get("issues") or []:
        if issue.get("severity") == "high":
            uncertainty.append({"claim_id": issue.get("claim_id"), "issue": issue.get("kind"),
                                "note": issue.get("detail")})

    counts = {
        "claims": len(public_claims),
        "with_verbatim_evidence": sum(1 for c in public_claims if c["evidence"].get("verbatim")),
        "nanopublications": len(tri.get("infos") or []),
        "quads": len(tri.get("quads") or []),
        "graphs": len(tri.get("graphs") or []),
    }

    result = {
        "case_id": (case or {}).get("case_id") or (case or {}).get("id") or "unknown-case",
        "task": {
            "challenge": "product-arena-09-0e8befd4",
            "topic": "阅读14｜Nanopublication",
            "description": (task_text or "")[:2000],
        },
        # status is set by report.finalise(): "ok" only when the run delivered what it promised
        "status": "partial",
        "status_reason": "",
        "document": {
            "title": doc_meta.get("title"),
            "authors": doc_meta.get("authors") or [],
            "year": doc_meta.get("year"),
            "doi": doc_meta.get("doi"),
            "pages": doc_meta.get("pages"),
            "language": doc_meta.get("language"),
            "file_name": doc_meta.get("file_name"),
            "file_sha256": doc_meta.get("file_sha256"),
            "source_uri": doc_meta.get("source_uri"),
        },
        "claims": public_claims,
        "evidence": evidence,
        "sources": deduped_sources,
        "provenance": {
            "paper": doc_meta,
            "method": {
                "skill": "nanopub-claims",
                "pipeline": "layout-aware reading -> candidate claim chunks -> model segmentation -> deterministic verification -> nanopublication export",
                "verification": ["evidence verbatim", "numbers grounded", "atomicity", "hedge preservation",
                                 "controlled relation", "dedupe", "conflict"],
            },
        },
        "nanopublications": {
            "format": "TriG",
            "graphs_per_nanopub": 4,
            "roundtrip_ok": bool(tri.get("roundtrip_ok")),
            "document_hash": tri.get("doc_hash"),
            "items": tri.get("infos") or [],
            "files": {"trig": "nanopubs.trig", "nquads": "nanopubs.nq"},
        },
        "qa": qa.get("summary") or {},
        "counts": counts,
        "uncertainty": uncertainty,
        "notes": [],
        "artifacts": {
            "assertions_json": "assertions.json",
            "assertions_md": "assertions.md",
            "evidence_index": "evidence_index.md",
            "qa_report": "qa_report.json",
            "nanopubs_trig": "nanopubs.trig",
            "nanopubs_nquads": "nanopubs.nq",
            "run_manifest": "run_manifest.json",
            "document_markdown": "assertions.md",
        },
    }

    if mode not in ("none", None):
        names = contract_field_names(mode, spec)
        mapped = {}
        for name in names:
            low = name.lower()
            value = None
            if any(tag in low for tag in ("claim", "assert", "statement", "triple", "predicate")):
                value = public_claims
            elif any(tag in low for tag in ("evidence", "quote", "span", "support", "citation")):
                value = evidence
            elif any(tag in low for tag in ("provenance", "source", "meta", "identifier", "id")):
                value = result["provenance"]
            elif any(tag in low for tag in ("qa", "quality", "check", "verify", "score")):
                value = result["qa"]
            elif "status" in low:
                value = result["status"]
            elif any(tag in low for tag in ("markdown", "report", "document", "summary")):
                value = "assertions.md"
            elif any(tag in low for tag in ("count", "stat", "number")):
                value = counts
            if value is None:
                result["uncertainty"].append({
                    "field": name,
                    "note": "output_contract field has no matching artefact; left null rather than invented",
                })
            mapped[name] = value
        result["contract"] = {"mode": mode, "fields": names, "values": mapped}
    else:
        result["contract"] = {"mode": "none", "fields": [], "values": {}}
    result["artifacts"]["self_report"] = "self_report.md"
    result["artifacts"]["report"] = "report.md"
    # Rubric evidence, contract completeness and the decision trail are computed from the
    # assembled result, so they can never drift from what result.json actually says.
    report_mod.annotate(case, result, qa=qa, tri=tri, chunks=chunks)
    report_mod.finalise(case, result, qa=qa, tri=tri)
    return result


def _fmt_locator(claim):
    loc = (claim.get("provenance") or {}).get("locator") or {}
    bits = [f"p{loc.get('page')}"]
    if loc.get("block_id"):
        bits.append(loc["block_id"])
    if loc.get("unit_id"):
        bits.append(loc["unit_id"])
    if loc.get("char_start") is not None:
        bits.append(f"{loc['char_start']}:{loc['char_end']}")
    return " / ".join(str(b) for b in bits)


def build_assertions_md(result, claims):
    doc = result["document"]
    lines = [f"# Atomic assertions — {doc.get('title') or 'untitled'}", ""]
    meta_bits = []
    if doc.get("authors"):
        meta_bits.append(", ".join(doc["authors"]))
    if doc.get("year"):
        meta_bits.append(str(doc["year"]))
    if doc.get("doi"):
        meta_bits.append("doi:" + doc["doi"])
    meta_bits.append(f"{doc.get('pages')} pages")
    lines.append(" · ".join(str(b) for b in meta_bits))
    lines.append("")
    qa = result["qa"]
    lines.append(
        f"Status: **{result['status']}** · {qa.get('claims', 0)} claims · "
        f"verbatim evidence {qa.get('evidence_verbatim_rate', 0):.2f} · "
        f"atomicity {qa.get('atomicity_rate', 0):.2f} · QA score {qa.get('score', 0):.3f}"
    )
    lines.append("")
    lines.append("| ID | Claim | Relation | Evidence | Locator |")
    lines.append("|---|---|---|---|---|")
    for claim in claims:
        text = (claim.get("claim") or "").replace("|", "\\|")
        quote = ((claim.get("evidence") or {}).get("quote") or "").replace("|", "\\|")
        lines.append(
            f"| {claim.get('claim_id')} | {text} | {claim.get('relation')} | {quote[:120]} | {_fmt_locator(claim)} |"
        )
    lines.append("")
    lines.append("## Details")
    for claim in claims:
        evidence = claim.get("evidence") or {}
        lines.append("")
        lines.append(f"### {claim.get('claim_id')} — {claim.get('claim')}")
        lines.append("")
        lines.append(f"- subject: {claim.get('subject')}")
        lines.append(f"- relation: `{claim.get('relation')}`")
        lines.append(f"- object: {claim.get('object')}")
        lines.append(f"- type: {claim.get('claim_type')} · confidence {claim.get('confidence')}"
                     f" ({claim.get('confidence_basis') or 'no basis stated'})")
        qualifiers = claim.get("qualifiers") or {}
        if qualifiers:
            lines.append("- qualifiers: " + "; ".join(f"{k}={v}" for k, v in qualifiers.items()))
        lines.append(f"- evidence: “{evidence.get('quote')}”")
        lines.append(f"- locator: {_fmt_locator(claim)} · role {evidence.get('role')} · verbatim {evidence.get('verbatim')}")
        np_info = claim.get("nanopub") or {}
        if np_info:
            lines.append(f"- nanopub: {np_info.get('np_uri')} (hash {np_info.get('np_hash', '')[:16]}…)")
        for item in claim.get("uncertainty") or []:
            lines.append(f"- uncertainty: {item}")
    return "\n".join(lines) + "\n"


def build_evidence_index(claims):
    lines = ["# Evidence index", ""]
    lines.append("Every row is re-readable without private context: unit id, block id, character "
                 "span inside the normalised unit text, and the verbatim quote.")
    lines.append("")
    by_page = {}
    for claim in claims:
        loc = (claim.get("provenance") or {}).get("locator") or {}
        by_page.setdefault(loc.get("page") or 0, []).append((claim, loc))
    for page in sorted(by_page):
        lines.append(f"## Page {page}")
        lines.append("")
        for claim, loc in by_page[page]:
            quote = (claim.get("evidence") or {}).get("quote") or ""
            lines.append(f"- `{claim.get('claim_id')}` · unit {loc.get('unit_id')} · "
                         f"{loc.get('block_id')} · char {loc.get('char_start')}-{loc.get('char_end')} "
                         f"— “{quote}”")
        lines.append("")
    return "\n".join(lines)


def write_outputs(paths, result, claims, tri, qa, run_manifest, case=None, chunks=None):
    out = paths.out
    os.makedirs(out, exist_ok=True)
    artifacts = result.setdefault("artifacts", {})
    notes = result.setdefault("notes", [])
    figures = (
        ("nanopub_svg", "nanopub.svg", lambda: render_mod.nanopub_svg(result)),
        ("claims_svg", "claims.svg", lambda: render_mod.claims_strip_svg(result)),
    )
    for key, filename, build in figures:
        try:
            if render_mod is None:
                raise RuntimeError("render module unavailable")
            write_text(os.path.join(out, filename), build())
            artifacts[key] = filename
        except Exception as exc:  # a broken figure is a note, never a failed export
            notes.append("figure %s skipped: %s: %s" % (filename, type(exc).__name__, exc))
    write_text(os.path.join(out, "assertions.md"), build_assertions_md(result, claims))
    write_text(os.path.join(out, "evidence_index.md"), build_evidence_index(claims))
    write_json(os.path.join(out, "assertions.json"), {"claims": [_claim_public(c) for c in claims]})
    write_json(os.path.join(out, "qa_report.json"), qa)
    write_text(os.path.join(out, "nanopubs.trig"), tri.get("trig") or "")
    write_text(os.path.join(out, "nanopubs.nq"), tri.get("nquads") or "")
    write_json(os.path.join(out, "run_manifest.json"), run_manifest)
    artifacts["self_report"] = "self_report.md"
    artifacts["report"] = "report.md"
    # The three files written below are declared pending so quality() measures the set of
    # artefacts the run actually promises, not a half-written directory.
    pending = {"result.json", "self_report.md", "report.md"}
    report_mod.finalise(case, result, claims, qa, tri, out_dir=out,
                        promised=report_mod.MANDATORY_ARTIFACTS, pending=pending)
    write_text(os.path.join(out, "self_report.md"), result.get("self_report_markdown") or "")
    write_text(os.path.join(out, "report.md"), report_mod.report_markdown(case or {}, result))
    write_json(os.path.join(out, "result.json"), result)
    return {
        "out": out,
        "files": sorted(os.listdir(out)),
    }


def write_empty(paths, result):
    """Write the honest minimum for a run with no material: result.json, report.md, self report."""
    out = paths.out
    os.makedirs(out, exist_ok=True)
    write_json(os.path.join(out, "result.json"), result)
    write_text(os.path.join(out, "self_report.md"), result.get("self_report_markdown") or "")
    write_text(os.path.join(out, "report.md"), report_mod.report_markdown({}, result))
    return {"out": out, "files": sorted(os.listdir(out)), "empty": True}


def run_manifest(meta, qa, tri, chunks, claims, started, finished, notes=None):
    return {
        "skill": "nanopub-claims",
        "skill_version": meta.get("skill_version"),
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "started_at": started,
        "finished_at": finished,
        "document": {
            "file_name": meta.get("file_name"),
            "file_sha256": meta.get("file_sha256"),
            "pages": meta.get("pages"),
            "language": meta.get("language"),
        },
        "budget": {
            "model_requests_used": len(chunks),
            "model_requests_limit": 64,
            "chunks": len(chunks),
        },
        "counts": {
            "claims": len(claims),
            "quads": len(tri.get("quads") or []),
            "nanopublications": len(tri.get("infos") or []),
        },
        "qa": qa.get("summary") or {},
        "nanopub_ids": [i.get("np_uri") for i in (tri.get("infos") or [])],
        "notes": notes or [],
    }
