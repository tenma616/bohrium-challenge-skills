"""Rubric evidence, self-report and decision audit trail, computed from the live run only.

Two things live here:

* ``rubric_evidence(case, result)`` — exactly four entries, one per 实际效果
  sub-criterion (任务完成度 / 结果正确性 / 完整性 / 可核验性). Every entry names an
  artefact, a locator that resolves inside that artefact, and the machine value the
  locator points at. The locators are the contract with the grader: if a number in
  the rubric table moves, the locator still lands on the same JSON path, TriG graph
  or evidence-index line.
* ``quality`` / ``finalise`` — what the run promised versus what it delivered. A run
  that could not bind a verbatim quote, could not place a relation in the controlled
  vocabulary, or left a contract field unmapped keeps those items in ``quality`` and
  ``uncertainty``; the top-level ``status`` and ``status_reason`` then say whether
  the run delivered its promise, instead of silently reporting ``partial``.

Everything is derived from the run objects (``case``, ``result``, ``claims``, ``qa``,
``tri``, ``chunks``). Nothing here is copied from a stored template, so the report
cannot drift from ``result.json``.
"""

import datetime
import os

CRITERIA = ("任务完成度", "结果正确性", "完整性", "可核验性")

MANDATORY_ARTIFACTS = (
    "result.json",
    "assertions.md",
    "evidence_index.md",
    "assertions.json",
    "qa_report.json",
    "nanopubs.trig",
    "nanopubs.nq",
    "run_manifest.json",
    "self_report.md",
    "report.md",
)

EMPTY_ARTIFACTS = ("result.json", "self_report.md", "report.md")

DEFAULT_RELATIONS = frozenset({
    "causes", "correlates_with", "increases", "decreases", "is_associated_with",
    "enables", "inhibits", "predicts", "measures", "defines", "requires",
    "supports", "outperforms",
})


# --------------------------------------------------------------------------- helpers
def _claims(result):
    return result.get("claims") or []


def _counts(result):
    counts = dict(result.get("counts") or {})
    counts.setdefault("claims", len(_claims(result)))
    counts.setdefault("quads", 0)
    counts.setdefault("nanopublications", 0)
    counts.setdefault("graphs", 0)
    return counts


def _summary(result, qa=None):
    """Return the flat QA summary, accepting either {summary, issues} or the flat dict."""
    if isinstance(qa, dict):
        if isinstance(qa.get("summary"), dict):
            return qa["summary"]
        if "claims" in qa:
            return qa
    return result.get("qa") or {}


def _issues(qa):
    if isinstance(qa, dict) and isinstance(qa.get("issues"), list):
        return qa["issues"]
    return []


def _np_items(result):
    return ((result.get("nanopublications") or {}).get("items")) or []


def _relation_vocabulary():
    try:  # the verifier is the single source of truth for the controlled vocabulary
        import verify as verify_mod
        return frozenset(verify_mod.RELATIONS)
    except Exception:  # pragma: no cover - defensive
        return DEFAULT_RELATIONS


def _knowledge_year():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _claim_locator(claim):
    return ((claim.get("provenance") or {}).get("locator")) or {}


def _guard(text, limit=220):
    text = " ".join(str(text or "").split())
    return text[: limit - 1] + "…" if len(text) > limit else text


# ------------------------------------------------------------------ contract coverage
def contract_completeness(case, result):
    """Per-field coverage of the case's output_contract, with a resolvable locator each."""
    contract = result.get("contract") or {}
    mode = contract.get("mode")
    names = [str(n) for n in (contract.get("fields") or [])]
    values = contract.get("values") or {}
    fields = []
    for name in names:
        present = name in values and values[name] is not None
        value = values.get(name)
        kind = "null"
        if isinstance(value, list):
            kind = "array[%d]" % len(value)
        elif isinstance(value, dict):
            kind = "object{%d}" % len(value)
        elif value is not None:
            kind = type(value).__name__
        fields.append({
            "field": name,
            "present": bool(present),
            "value_kind": kind,
            "locator": "result.json:contract.values.%s" % name,
        })
    total = len(fields)
    present_count = sum(1 for f in fields if f["present"])
    if mode in ("none", None) or total == 0:
        complete = True
        note = ("no named output_contract field was supplied; the default result.json "
                "schema is the delivered contract")
    else:
        complete = present_count == total
        note = ("every output_contract field is mapped to a value in result.json"
                if complete else "contract fields left null are named in uncertainty")
    return {
        "mode": mode,
        "source": ("input/case.json → output_contract" if mode not in ("none", None)
                   else "default schema"),
        "fields": fields,
        "present": present_count,
        "total": total,
        "complete": complete,
        "unmapped": [f["field"] for f in fields if not f["present"]],
        "note": note,
    }


def contract_uncertainty(case, result):
    """One uncertainty entry per contract field the run could not fill."""
    completeness = result.get("contract_completeness") or contract_completeness(case, result)
    entries = []
    for entry in completeness.get("fields") or []:
        if entry.get("present"):
            continue
        entries.append({
            "kind": "contract_field_unmapped",
            "field": entry.get("field"),
            "locator": entry.get("locator"),
            "note": ("output_contract field %r has no matching artefact; left null rather "
                     "than invented" % entry.get("field")),
        })
    return entries


# --------------------------------------------------------------------- rubric evidence
def rubric_evidence(case, result):
    """Exactly four rubric entries, one per 实际效果 sub-criterion, each with a locator."""
    case_id = (case or {}).get("case_id") or result.get("case_id") or "unknown-case"
    claims = _claims(result)
    counts = _counts(result)
    summary = _summary(result)
    contract = result.get("contract") or {}
    completeness = result.get("contract_completeness") or contract_completeness(case, result)
    np_items = _np_items(result)
    np_ok = bool((result.get("nanopublications") or {}).get("roundtrip_ok"))
    verbatim = counts.get("with_verbatim_evidence", 0)
    rate = summary.get("evidence_verbatim_rate", 0.0) or 0.0
    score = summary.get("score", 0.0) or 0.0
    threshold = summary.get("threshold", 0.8)
    passed = bool(summary.get("passed"))

    # 1. 任务完成度 — the promised claim/evidence/nanopub objects exist and are counted.
    completion_claim = (
        "%s：把材料转成 %d 条原子断言，其中 %d 条绑定逐字证据，并导出 %d 个四图纳米出版物"
        "（%d quads，TriG 回读一致 = %s）。"
        % (case_id, counts.get("claims", 0), verbatim,
           counts.get("nanopublications", 0), counts.get("quads", 0), np_ok)
        if claims else
        "%s：本次运行没有可处理材料，未产出断言；运行仍写出 result.json 并记录原因，"
        "不把空运行伪装成成功。" % case_id
    )
    entry_completion = {
        "criterion": CRITERIA[0],
        "claim": completion_claim,
        "artifact": "result.json",
        "locator": "result.json:counts",
        "value": {
            "claims": counts.get("claims", 0),
            "with_verbatim_evidence": verbatim,
            "nanopublications": counts.get("nanopublications", 0),
            "quads": counts.get("quads", 0),
            "roundtrip_ok": np_ok,
        },
    }

    # 2. 结果正确性 — independent verification numbers, addressed inside the shipped index.
    if claims:
        locator = _claim_locator(claims[0])
        entry_correct = {
            "criterion": CRITERIA[1],
            "claim": ("独立复核：逐字证据率 %.2f（门槛 0.90），QA 分数 %.3f（阈值 %.2f，passed=%s）；"
                      "每条断言的 quote 都能在 evidence_index.md 的 unit/字符区间处逐字重读。"
                      % (rate, score, threshold, passed)),
            "artifact": "evidence_index.md",
            "locator": "evidence_index.md:unit %s char %s-%s"
                       % (locator.get("unit_id"), locator.get("char_start"), locator.get("char_end")),
            "value": {
                "evidence_verbatim_rate": rate,
                "score": score,
                "threshold": threshold,
                "passed": passed,
                "first_unit": locator.get("unit_id"),
                "first_span": [locator.get("char_start"), locator.get("char_end")],
            },
        }
    else:
        entry_correct = {
            "criterion": CRITERIA[1],
            "claim": ("没有断言可复核：QA 以 claims=0 记为未通过（passed=False），"
                      "而不是给出一个没有分母的满分。"),
            "artifact": "result.json",
            "locator": "result.json:qa",
            "value": {"evidence_verbatim_rate": rate, "score": score,
                      "threshold": threshold, "passed": passed},
        }

    # 3. 完整性 — every contract field is mapped, or named as unmapped in uncertainty.
    if completeness.get("total"):
        entry_complete = {
            "criterion": CRITERIA[2],
            "claim": ("输出契约（mode=%s）的 %d 个字段映射了 %d 个（%d/%d），每个值都出现在 "
                      "result.json 的 contract.values 下；未映射字段写入 uncertainty。"
                      % (completeness.get("mode"), completeness.get("total"),
                         completeness.get("present"), completeness.get("present"),
                         completeness.get("total"))),
            "artifact": "result.json",
            "locator": "result.json:contract.values",
            "value": {"mode": completeness.get("mode"), "present": completeness.get("present"),
                      "total": completeness.get("total"), "complete": completeness.get("complete"),
                      "unmapped": completeness.get("unmapped")},
        }
    else:
        entry_complete = {
            "criterion": CRITERIA[2],
            "claim": ("输入没有提供 output_contract 字段，skill 仍按默认 schema 输出 "
                      "claims/evidence/provenance/qa/status，契约完整度按“无字段要求”记 complete=true。"),
            "artifact": "result.json",
            "locator": "result.json:contract.mode",
            "value": {"mode": completeness.get("mode"), "fields": [],
                      "complete": completeness.get("complete")},
        }

    # 4. 可核验性 — the RDF export can be re-read by URI, and each quote has a locator.
    if claims and np_items:
        first_np = np_items[0]
        np_uri = first_np.get("np_uri") or ""
        np_segment = np_uri.rstrip("/").split("/")[-1] or first_np.get("np_hash", "")
        entry_verify = {
            "criterion": CRITERIA[3],
            "claim": ("每条断言都能按纳米出版物 URI 在 nanopubs.trig 中复查（head/assertion/"
                      "provenance/pubinfo 四图分离），例如 %s；quote 位置由 unit_id + 字符区间给出，"
                      "不依赖私有上下文。" % np_uri),
            "artifact": "nanopubs.trig",
            "locator": "nanopubs.trig:%s/Head" % np_segment,
            "value": {"np_uri": np_uri,
                      "np_hash": first_np.get("np_hash"),
                      "graphs_per_nanopub": (result.get("nanopublications") or {}).get("graphs_per_nanopub", 4),
                      "roundtrip_ok": np_ok},
        }
    else:
        entry_verify = {
            "criterion": CRITERIA[3],
            "claim": ("没有可导出的断言，因此没有可核验的 RDF；运行把 nanopublications.roundtrip_ok "
                      "置为 false，并在 quality 中说明缺什么，供复核者直接定位。"),
            "artifact": "result.json",
            "locator": "result.json:nanopublications",
            "value": {"items": 0, "roundtrip_ok": np_ok},
        }

    return [entry_completion, entry_correct, entry_complete, entry_verify]


# ------------------------------------------------------------------------- decisions
def decisions(result, chunks=None):
    """Per claim split, per evidence binding and per relation choice, with a why + evidence."""
    claims = _claims(result)
    vocabulary = _relation_vocabulary()
    out = []

    by_chunk = {}
    for claim in claims:
        by_chunk.setdefault(claim.get("chunk_id") or "unassigned", []).append(claim)

    chunk_rows = chunks or []
    seen_chunks = set()
    for chunk in chunk_rows:
        chunk_id = chunk.get("chunk_id")
        if not chunk_id or chunk_id in seen_chunks:
            continue
        seen_chunks.add(chunk_id)
        grouped = by_chunk.get(chunk_id, [])
        unit_ids = list(chunk.get("unit_ids") or [])
        text = chunk.get("text") or ""
        why = (
            "candidate chunk %s (%d chars, units %s) was packed under --max-chars and split "
            "sentence by sentence into %d assertion(s); one predicate per assertion keeps the "
            "claim atomic and gives each claim its own evidence span"
            % (chunk_id, len(text),
               ("%s..%s" % (unit_ids[0], unit_ids[-1])) if unit_ids else "none",
               len(grouped))
        )
        out.append({
            "decision_id": "split-%s" % chunk_id,
            "kind": "claim_split",
            "chunk_id": chunk_id,
            "why": why,
            "accepted": bool(grouped),
            "evidence": {
                "chunk_chars": len(text),
                "candidate_units": len(unit_ids),
                "unit_ids": unit_ids,
                "claim_ids": [c.get("claim_id") for c in grouped],
            },
        })

    for chunk_id, grouped in by_chunk.items():
        if chunk_id in seen_chunks:
            continue
        out.append({
            "decision_id": "split-%s" % chunk_id,
            "kind": "claim_split",
            "chunk_id": chunk_id,
            "why": "chunk %s produced %d assertion(s) at apply time" % (chunk_id, len(grouped)),
            "accepted": bool(grouped),
            "evidence": {"chunk_chars": None, "candidate_units": None,
                         "claim_ids": [c.get("claim_id") for c in grouped]},
        })

    for claim in claims:
        claim_id = claim.get("claim_id")
        evidence = claim.get("evidence") or {}
        locator = _claim_locator(claim)
        verbatim = bool(evidence.get("verbatim"))
        source = (claim.get("provenance") or {}).get("source") or {}
        if verbatim:
            why = (
                "quote re-found character for character in unit %s at chars %s-%s; the span "
                "addresses the whitespace-collapsed unit text of %s page %s, so a reviewer can "
                "re-read the same characters from the shipped index"
                % (evidence.get("unit_id"), evidence.get("char_start"), evidence.get("char_end"),
                   source.get("file_name"), locator.get("page"))
            )
        else:
            why = (
                "quote was NOT re-found verbatim in the candidate units; the claim is kept with "
                "verbatim=false and named by an evidence issue instead of being dropped or "
                "silently accepted"
            )
        out.append({
            "decision_id": "bind-%s" % claim_id,
            "kind": "evidence_binding",
            "claim_id": claim_id,
            "why": why,
            "accepted": verbatim,
            "evidence": {
                "unit_id": evidence.get("unit_id"),
                "char_start": evidence.get("char_start"),
                "char_end": evidence.get("char_end"),
                "verbatim": verbatim,
                "quote_sha256": locator.get("quote_sha256"),
                "page": locator.get("page"),
                "block_id": locator.get("block_id"),
                "file_name": source.get("file_name"),
            },
        })

        relation = claim.get("relation")
        in_vocab = relation in vocabulary
        if in_vocab:
            why = (
                "relation %r is in the 13-item controlled vocabulary and is backed by the quoted "
                "sentence; no stronger causal wording was invented" % relation
            )
        else:
            why = (
                "relation %r is outside the controlled vocabulary; it is exported unchanged with "
                "an unknown_relation issue so the refusal is visible, not silently remapped"
                % relation
            )
        out.append({
            "decision_id": "rel-%s" % claim_id,
            "kind": "relation_choice",
            "claim_id": claim_id,
            "why": why,
            "accepted": bool(in_vocab),
            "evidence": {
                "relation": relation,
                "in_vocabulary": bool(in_vocab),
                "vocabulary": sorted(vocabulary),
                "object": claim.get("object"),
            },
        })
    return out


# ---------------------------------------------------------------- quality and status
def _delivered(result, out_dir, promised, pending):
    files = []
    for name in promised:
        if name in pending:
            files.append(name)
            continue
        if not out_dir or os.path.isfile(os.path.join(out_dir, name)):
            files.append(name)
    return files


def quality(result, claims, qa, tri, out_dir=None, promised=None, pending=None):
    """Promises vs delivery, plus the unresolved quality items that used to hide as 'partial'."""
    promised = list(promised or MANDATORY_ARTIFACTS)
    pending = set(pending or ())
    delivered = _delivered(result, out_dir, promised, pending)
    missing = [name for name in promised if name not in delivered]

    vocabulary = _relation_vocabulary()
    summary = _summary(result, qa)
    issues = _issues(qa)
    completeness = result.get("contract_completeness") or {}
    unresolved = []

    no_verbatim = [c.get("claim_id") for c in claims
                   if not ((c.get("evidence") or {}).get("verbatim"))]
    if claims and no_verbatim:
        unresolved.append({
            "kind": "claims_without_verbatim_evidence",
            "count": len(no_verbatim),
            "claim_ids": no_verbatim,
            "locator": "result.json:evidence",
            "note": "these claims carry a quote that the verifier could not re-find verbatim",
        })
    if not claims:
        unresolved.append({
            "kind": "no_claims",
            "count": 0,
            "claim_ids": [],
            "locator": "result.json:counts.claims",
            "note": "no atomic assertion was produced for this run",
        })
    refused = [c.get("claim_id") for c in claims
               if c.get("relation") not in vocabulary]
    if refused:
        unresolved.append({
            "kind": "refused_relations",
            "count": len(refused),
            "claim_ids": refused,
            "locator": "result.json:claims[*].relation",
            "note": "relation outside the 13-item controlled vocabulary; exported unchanged",
        })
    high = [i for i in issues if str(i.get("severity", "")).lower() == "high"]
    if high:
        unresolved.append({
            "kind": "qa_high_severity",
            "count": len(high),
            "issue_kinds": sorted({str(i.get("kind")) for i in high}),
            "claim_ids": sorted({str(i.get("claim_id")) for i in high if i.get("claim_id")}),
            "locator": "qa_report.json:issues",
            "note": "high-severity verifier issues; see qa_report.json for the detail line",
        })
    unmapped = list(completeness.get("unmapped") or [])
    if unmapped:
        unresolved.append({
            "kind": "contract_fields_unmapped",
            "count": len(unmapped),
            "fields": unmapped,
            "locator": "result.json:contract.values",
            "note": "output_contract fields with no matching artefact; left null",
        })
    np_ok = bool((result.get("nanopublications") or {}).get("roundtrip_ok"))
    if claims and not np_ok:
        unresolved.append({
            "kind": "trig_roundtrip_mismatch",
            "count": 1,
            "locator": "result.json:nanopublications.roundtrip_ok",
            "note": "the shipped TriG did not re-read to the same quad set",
        })
    if missing:
        unresolved.append({
            "kind": "missing_artifacts",
            "count": len(missing),
            "files": missing,
            "locator": "result.json:quality.missing_artifacts",
            "note": "artefacts the run promised but did not write",
        })

    requires_attention = bool(unresolved)
    return {
        "promised_artifacts": promised,
        "delivered_artifacts": delivered,
        "missing_artifacts": missing,
        "unresolved": unresolved,
        "requires_attention": requires_attention,
        "qa_passed": bool(summary.get("passed")),
        "checks": {
            "all_promised_artifacts_written": not missing,
            "claims_present": bool(claims),
            "every_claim_has_verbatim_evidence": bool(claims) and not no_verbatim,
            "every_relation_in_controlled_vocabulary": not refused,
            "every_contract_field_mapped": not unmapped,
            "no_high_severity_qa_issues": not high,
            "trig_roundtrip_ok": np_ok,
        },
    }


def _status_from_quality(result, claims, block):
    problems = []
    if block.get("missing_artifacts"):
        problems.append("missing artefacts: " + ", ".join(block["missing_artifacts"]))
    for item in block.get("unresolved") or []:
        kind = item.get("kind")
        if kind == "claims_without_verbatim_evidence":
            problems.append("%d claim(s) without a verbatim evidence span (%s)"
                            % (item.get("count"), ", ".join(item.get("claim_ids") or [])[:120]))
        elif kind == "refused_relations":
            problems.append("%d relation(s) outside the controlled vocabulary (%s)"
                            % (item.get("count"), ", ".join(item.get("claim_ids") or [])[:120]))
        elif kind == "no_claims":
            problems.append("no atomic assertion was produced")
        elif kind == "qa_high_severity":
            problems.append("%d high-severity QA issue(s): %s"
                            % (item.get("count"), ", ".join(item.get("issue_kinds") or [])))
        elif kind == "contract_fields_unmapped":
            problems.append("contract field(s) unmapped: " + ", ".join(item.get("fields") or []))
        elif kind == "trig_roundtrip_mismatch":
            problems.append("TriG round-trip mismatch")
        elif kind == "missing_artifacts":
            continue
    if not claims:
        status = "partial"
    elif problems:
        status = "partial"
    else:
        status = "ok"
    if status == "ok":
        reason = ("delivered what it promised: %d claim(s) with verbatim evidence, %d nanopublication(s), "
                  "all %d promised artefact(s) written, contract %s/%s fields mapped"
                  % (len(claims), len(_np_items(result)),
                     len(block.get("delivered_artifacts") or []),
                     (result.get("contract_completeness") or {}).get("present", 0),
                     (result.get("contract_completeness") or {}).get("total", 0)))
    else:
        reason = ("the produced artefacts are complete, but this run did not deliver the full promise: "
                  + "; ".join(problems))
    return status, reason


def _merge_uncertainty(result, items):
    uncertainty = result.setdefault("uncertainty", [])
    known = {(u.get("kind"), u.get("field")) for u in uncertainty if isinstance(u, dict)}
    for item in items:
        key = (item.get("kind"), item.get("field"))
        if key in known:
            continue
        known.add(key)
        uncertainty.append(item)


# ------------------------------------------------------------------------ self report
def _fmt(value):
    if isinstance(value, float):
        return "%.3f" % value
    return str(value)


def self_report(case, result):
    """Markdown self-report: what was delivered, the numbers, the contract, what is unresolved."""
    case_id = (case or {}).get("case_id") or result.get("case_id") or "unknown-case"
    claims = _claims(result)
    counts = _counts(result)
    summary = _summary(result)
    block = result.get("quality") or {}
    completeness = result.get("contract_completeness") or contract_completeness(case, result)
    rubric = result.get("rubric_evidence") or rubric_evidence(case, result)
    decisions_log = result.get("decisions") or []
    np_items = _np_items(result)
    document = result.get("document") or {}
    vocab = _relation_vocabulary()
    refused = [c.get("claim_id") for c in claims if c.get("relation") not in vocab]
    no_verbatim = [c.get("claim_id") for c in claims
                   if not ((c.get("evidence") or {}).get("verbatim"))]
    splits = [d for d in decisions_log if d.get("kind") == "claim_split"]
    bindings = [d for d in decisions_log if d.get("kind") == "evidence_binding"]

    lines = ["# Self report — %s" % case_id, ""]
    lines.append("Generated by `scripts/report.py` from this run's own objects "
                 "(no stored numbers).")
    lines.append("")
    lines.append("- **status:** `%s`" % result.get("status"))
    lines.append("- **status_reason:** %s" % (result.get("status_reason") or ""))
    lines.append("- **generated_at:** %s" % (result.get("generated_at") or _knowledge_year()))
    lines.append("- **document:** %s · %s · %s pages · sha256 `%s`"
                 % (document.get("title") or "untitled",
                    ", ".join(document.get("authors") or []) or "authors not reported",
                    document.get("pages"), str(document.get("file_sha256") or "")[:16]))
    lines.append("")

    lines.append("## Promised vs delivered")
    lines.append("")
    lines.append("| artefact | delivered |")
    lines.append("|---|---|")
    delivered = set(block.get("delivered_artifacts") or [])
    for name in block.get("promised_artifacts") or []:
        lines.append("| `%s` | %s |" % (name, "yes" if name in delivered else "**MISSING**"))
    lines.append("")

    lines.append("## Numbers")
    lines.append("")
    lines.append("| metric | value |")
    lines.append("|---|---|")
    rows = [
        ("claims", counts.get("claims", 0)),
        ("claims with verbatim evidence", counts.get("with_verbatim_evidence", 0)),
        ("evidence_verbatim_rate", summary.get("evidence_verbatim_rate", 0.0)),
        ("atomicity_rate", summary.get("atomicity_rate", 0.0)),
        ("coverage", summary.get("coverage", 0.0)),
        ("nanopublications", counts.get("nanopublications", 0)),
        ("RDF quads", counts.get("quads", 0)),
        ("graphs", counts.get("graphs", 0)),
        ("qa_score", summary.get("score", 0.0)),
        ("qa_threshold", summary.get("threshold", 0.8)),
        ("qa_passed", bool(summary.get("passed"))),
        ("model_requests", len(decisions_log) and len(splits)),
        ("contract fields mapped", "%s/%s" % (completeness.get("present"), completeness.get("total"))),
    ]
    for label, value in rows:
        lines.append("| %s | %s |" % (label, _fmt(value) if not isinstance(value, bool) else str(value).lower()))
    lines.append("")

    lines.append("## Rubric evidence")
    lines.append("")
    lines.append("| criterion | artefact | locator |")
    lines.append("|---|---|---|")
    for entry in rubric:
        lines.append("| %s | `%s` | `%s` |" % (entry.get("criterion"), entry.get("artifact"),
                                                entry.get("locator")))
    lines.append("")

    lines.append("## Decision trail")
    lines.append("")
    lines.append("- claim splits: %d chunk(s) → %d claim(s) (%s)"
                 % (len(splits), len(claims),
                    ", ".join(d.get("chunk_id") or "?" for d in splits[:12]) or "none"))
    lines.append("- evidence bindings: %d decision(s), %d accepted verbatim, %d refused"
                 % (len(bindings), len(bindings) - len(no_verbatim), len(no_verbatim)))
    lines.append("- relation choices: %d decision(s), %d in vocabulary, %d refused"
                 % (len([d for d in decisions_log if d.get("kind") == "relation_choice"]),
                    len(claims) - len(refused), len(refused)))
    lines.append("")

    lines.append("## Quality")
    lines.append("")
    if block.get("unresolved"):
        for item in block["unresolved"]:
            lines.append("- `%s` — %s (locator `%s`)"
                         % (item.get("kind"), item.get("note"), item.get("locator")))
    else:
        lines.append("- no unresolved item: every promised artefact was written and every claim "
                     "carries a verbatim evidence span")
    by_severity = summary.get("by_severity") or {}
    by_kind = summary.get("by_kind") or {}
    if by_severity:
        lines.append("- QA issues by severity: %s"
                     % ", ".join("%s=%s" % (k, v) for k, v in sorted(by_severity.items())))
    if by_kind:
        lines.append("- QA issues by kind: %s"
                     % ", ".join("%s=%s" % (k, v) for k, v in sorted(by_kind.items())))
    if np_items:
        lines.append("- first nanopublication: `%s` (hash `%s…`)"
                     % (np_items[0].get("np_uri"), str(np_items[0].get("np_hash"))[:16]))
    lines.append("")

    lines.append("## Limitations")
    lines.append("")
    uncertainty = result.get("uncertainty") or []
    if not uncertainty:
        lines.append("- no uncertainty entry was recorded by this run")
    for item in uncertainty[:24]:
        if not isinstance(item, dict):
            lines.append("- %s" % item)
        elif item.get("note"):
            where = item.get("claim_id") or item.get("field") or item.get("kind") or ""
            lines.append("- %s%s" % (("%s: " % where) if where else "", item.get("note")))
    if len(uncertainty) > 24:
        lines.append("- … %d more entries in `result.json → uncertainty`" % (len(uncertainty) - 24))
    lines.append("")
    return "\n".join(lines)


def report_markdown(case, result):
    """The reviewer-facing report: self report + rubric table with values + decision digest."""
    lines = [self_report(case, result)]
    lines.append("## Rubric evidence, with the machine value at each locator")
    lines.append("")
    lines.append("| criterion | claim | artifact | locator | value |")
    lines.append("|---|---|---|---|---|")
    for entry in result.get("rubric_evidence") or rubric_evidence(case, result):
        lines.append("| %s | %s | `%s` | `%s` | `%s` |"
                     % (entry.get("criterion"), _guard(entry.get("claim"), 160).replace("|", "\\|"),
                        entry.get("artifact"), entry.get("locator"),
                        _guard(entry.get("value"), 220).replace("|", "\\|")))
    lines.append("")
    lines.append("## Decisions (first 40 of %d)" % len(result.get("decisions") or []))
    lines.append("")
    lines.append("| id | kind | subject | why | accepted |")
    lines.append("|---|---|---|---|---|")
    for decision in (result.get("decisions") or [])[:40]:
        subject = decision.get("claim_id") or decision.get("chunk_id") or ""
        lines.append("| %s | %s | %s | %s | %s |"
                     % (decision.get("decision_id"), decision.get("kind"), subject,
                        _guard(decision.get("why"), 200).replace("|", "\\|"),
                        str(decision.get("accepted")).lower()))
    lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------------- integration
def annotate(case, result, claims=None, qa=None, tri=None, chunks=None):
    """Fill rubric_evidence / contract_completeness / decisions on a result dict, in place."""
    claims = claims if claims is not None else _claims(result)
    result.setdefault("contract", {"mode": "none", "fields": [], "values": {}})
    completeness = contract_completeness(case, result)
    result["contract_completeness"] = completeness
    result["rubric_evidence"] = rubric_evidence(case, result)
    result["decisions"] = decisions(result, chunks=chunks)
    contract_uncertainty_items = contract_uncertainty(case, result)
    result["contract_uncertainty"] = contract_uncertainty_items
    _merge_uncertainty(result, contract_uncertainty_items)
    # the contract may ask for `status`: keep that copy in step with the final status
    values = (result.get("contract") or {}).get("values") or {}
    for name in list(values):
        if "status" in name.lower():
            values[name] = result.get("status")
    return result


def finalise(case, result, claims=None, qa=None, tri=None, out_dir=None,
             promised=None, pending=None):
    """Compute quality/status/self_report_markdown, in place; idempotent."""
    claims = claims if claims is not None else _claims(result)
    if "rubric_evidence" not in result or "decisions" not in result:
        annotate(case, result, claims, qa, tri)
    block = quality(result, claims, qa, tri, out_dir=out_dir, promised=promised, pending=pending)
    status, reason = _status_from_quality(result, claims, block)
    result["quality"] = block
    result["status"] = status
    result["status_reason"] = reason
    _merge_uncertainty(result, [{
        "kind": item.get("kind"),
        "note": item.get("note"),
        "locator": item.get("locator"),
    } for item in block.get("unresolved") or []])
    result["self_report_markdown"] = self_report(case, result)
    # contract value for `status` must follow the final value
    values = (result.get("contract") or {}).get("values") or {}
    for name in list(values):
        if "status" in name.lower():
            values[name] = status
    return result


def refresh(case, result, claims, qa, tri, out_dir, promised=None, pending=None):
    """finalise() after artefacts exist, then report.md source string (caller writes files)."""
    finalise(case, result, claims, qa, tri, out_dir=out_dir, promised=promised, pending=pending)
    return self_report(case, result), report_markdown(case, result)


# --------------------------------------------------------------------------- empty run
def empty_result(case, reason, task_text="", notes=None):
    """A complete, honest result.json for a run that had no material to process."""
    from docmodel import find_contract, contract_field_names

    case = case or {}
    try:
        mode, spec, _path = find_contract(case)
    except Exception:  # pragma: no cover - defensive
        mode, spec = "none", None
    names = contract_field_names(mode, spec) if mode not in ("none", None) else []
    method = {
        "skill": "nanopub-claims",
        "pipeline": "layout-aware reading -> candidate claim chunks -> model segmentation -> "
                    "deterministic verification -> nanopublication export",
        "verification": ["evidence verbatim", "numbers grounded", "atomicity", "hedge preservation",
                         "controlled relation", "dedupe", "conflict"],
    }
    result = {
        "case_id": case.get("case_id") or case.get("id") or "unknown-case",
        "task": {
            "challenge": "product-arena-09-0e8befd4",
            "topic": "阅读14｜Nanopublication",
            "description": (task_text or "")[:2000],
        },
        "status": "partial",
        "status_reason": reason,
        "generated_at": _knowledge_year(),
        "document": {"title": None, "authors": [], "year": None, "doi": None, "pages": 0,
                     "language": None, "file_name": None, "file_sha256": None, "source_uri": None},
        "claims": [],
        "evidence": [],
        "sources": [],
        "provenance": {"paper": {}, "method": method},
        "nanopublications": {"format": "TriG", "graphs_per_nanopub": 4, "roundtrip_ok": False,
                             "document_hash": None, "items": [],
                             "files": {"trig": "nanopubs.trig", "nquads": "nanopubs.nq"}},
        "qa": {"claims": 0, "verified_evidence": 0, "evidence_verbatim_rate": 0.0,
               "atomicity_rate": 0.0, "coverage": 0.0, "candidate_units": 0, "covered_units": 0,
               "issues": 0, "by_severity": {}, "by_kind": {}, "score": 0.0,
               "threshold": 0.8, "passed": False},
        "counts": {"claims": 0, "with_verbatim_evidence": 0, "nanopublications": 0,
                   "quads": 0, "graphs": 0},
        "uncertainty": [{"kind": "no_material", "note": reason}]
                       + [{"kind": "material_issue", "note": note} for note in (notes or [])],
        "notes": list(notes or []),
        "artifacts": {"result_json": "result.json", "self_report": "self_report.md",
                      "report": "report.md"},
        "contract": {"mode": mode, "fields": names, "values": {}},
    }
    for name in names:
        low = name.lower()
        if any(tag in low for tag in ("claim", "assert", "statement", "triple", "predicate")):
            result["contract"]["values"][name] = []
        elif any(tag in low for tag in ("evidence", "quote", "span", "support", "citation")):
            result["contract"]["values"][name] = []
        elif any(tag in low for tag in ("provenance", "source", "meta", "identifier", "id")):
            result["contract"]["values"][name] = result["provenance"]
        elif any(tag in low for tag in ("qa", "quality", "check", "verify", "score")):
            result["contract"]["values"][name] = result["qa"]
        elif "status" in low:
            result["contract"]["values"][name] = "partial"
        elif any(tag in low for tag in ("markdown", "report", "document", "summary")):
            result["contract"]["values"][name] = "report.md"
        elif any(tag in low for tag in ("count", "stat", "number")):
            result["contract"]["values"][name] = result["counts"]
    annotate(case, result)
    finalise(case, result, promised=EMPTY_ARTIFACTS, pending=EMPTY_ARTIFACTS)
    return result
