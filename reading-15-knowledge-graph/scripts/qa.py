"""Quality checks: what would a reviewer find wrong with this graph?

Each check answers one of the four topic criteria and returns issues instead of a
boolean, so a low score always comes with the reason and the location.
"""
from __future__ import annotations

from anchors import fold, locate_quote

SEVERITY_WEIGHT = {"high": 3.0, "medium": 1.0, "low": 0.4}


def _issue(kind, severity, detail, **extra):
    record = {"kind": kind, "severity": severity, "detail": detail}
    record.update(extra)
    return record


def _paragraph(sources_by_id, source_id, paragraph_id):
    source = sources_by_id.get(source_id) or {}
    for para in source.get("paragraphs") or []:
        if para.get("paragraph_id") == paragraph_id:
            return para.get("text") or ""
    return None


def check_entity_grounding(graph, sources_by_id):
    issues = []
    for node in graph["nodes"]:
        for prov in node.get("provenance") or []:
            text = _paragraph(sources_by_id, prov.get("source_id"), prov.get("paragraph_id"))
            if text is None:
                issues.append(
                    _issue(
                        "unknown_paragraph",
                        "high",
                        f"{node['label']}: provenance points at {prov.get('source_id')} {prov.get('paragraph_id')} which does not exist",
                        entity_id=node["entity_id"],
                    )
                )
                continue
            quote = prov.get("quote") or ""
            if not quote or not locate_quote(quote, text).get("found"):
                issues.append(
                    _issue(
                        "entity_not_verbatim",
                        "high",
                        f"{node['label']}: quote {quote[:60]!r} is not in {prov.get('source_id')} {prov.get('paragraph_id')}",
                        entity_id=node["entity_id"],
                    )
                )
    return issues


def _forms(node):
    forms = {node.get("label") or ""}
    forms |= set(node.get("labels") or [])
    forms |= set(node.get("surface_forms") or [])
    return {form for form in forms if form}


def check_relation_grounding(graph, sources_by_id):
    issues = []
    for edge in graph["edges"]:
        text = _paragraph(sources_by_id, edge.get("source_id"), edge.get("paragraph_id"))
        if text is None:
            issues.append(
                _issue(
                    "unknown_paragraph",
                    "high",
                    f"{edge['edge_id']}: evidence paragraph missing",
                    edge_id=edge["edge_id"],
                )
            )
            continue
        if not locate_quote(edge.get("quote") or "", text).get("found"):
            issues.append(
                _issue(
                    "relation_not_verbatim",
                    "high",
                    f"{edge['edge_id']}: quote {str(edge.get('quote'))[:60]!r} is not verbatim",
                    edge_id=edge["edge_id"],
                )
            )
        subj = graph["nodes_by_id"][edge["subject"]]["label"]
        obj = graph["nodes_by_id"][edge["object"]]["label"]
        subj_ok = any(locate_quote(form, text).get("found") for form in _forms(graph["nodes_by_id"][edge["subject"]]))
        obj_ok = any(locate_quote(form, text).get("found") for form in _forms(graph["nodes_by_id"][edge["object"]]))
        if not (subj_ok and obj_ok):
            issues.append(
                _issue(
                    "endpoints_not_in_evidence",
                    "medium",
                    f"{edge['edge_id']}: {subj!r} or {obj!r} is not in the quoted passage",
                    edge_id=edge["edge_id"],
                )
            )
    return issues


def check_duplicates(graph, aliases, conflicts):
    """Two nodes with the same folded label need either an alias or a conflict record."""
    explained = set()
    for alias in aliases or []:
        explained.add(fold(",".join(str(label) for label in alias.get("labels") or [])))
    conflict_labels = {fold(c.get("label")) for c in conflicts or []}
    issues = []
    seen = {}
    for node in graph["nodes"]:
        seen.setdefault(fold(node.get("label")), []).append(node)
    for label, nodes in seen.items():
        if len(nodes) < 2:
            continue
        if label in conflict_labels:
            continue
        issues.append(
            _issue(
                "duplicate_node",
                "medium",
                f"{len(nodes)} nodes share the label {nodes[0]['label']!r} without an alias or conflict record",
                entity_ids=[n["entity_id"] for n in nodes],
            )
        )
    return issues


def check_coverage(graph, sources_by_id):
    issues = []
    covered = set()
    for node in graph["nodes"]:
        for prov in node.get("provenance") or []:
            covered.add((prov.get("source_id"), prov.get("paragraph_id")))
    total = 0
    for source in sources_by_id.values():
        for para in source.get("paragraphs") or []:
            total += 1
            if (source.get("source_id"), para.get("paragraph_id")) not in covered:
                issues.append(
                    _issue(
                        "paragraph_without_entities",
                        "low",
                        f"{source.get('source_id')} {para.get('paragraph_id')} contributed no entity",
                        source_id=source.get("source_id"),
                        paragraph_id=para.get("paragraph_id"),
                    )
                )
    coverage = (len(covered) / total) if total else 0.0
    return issues, coverage


def check_queries(query_result):
    issues = []
    stats = query_result.get("stats") or {}
    if stats.get("answered", 0) < 3:
        issues.append(
            _issue(
                "too_few_answered_queries",
                "high",
                f"only {stats.get('answered', 0)} of {stats.get('total', 0)} queries are answerable from the graph",
            )
        )
    for result in query_result.get("queries") or []:
        if not result.get("answered"):
            issues.append(
                _issue("unanswered_query", "low", f"{result.get('query')}: {result.get('reason')}")
            )
        elif not result.get("evidence"):
            issues.append(
                _issue("answer_without_evidence", "medium", f"{result.get('query')} has no evidence attached")
            )
    return issues


def check_cross_paper_edges(graph, relations_module):
    issues = []
    for edge in relations_module.cross_paper_edges(graph["edges"], graph["nodes_by_id"]):
        issues.append(
            _issue(
                "cross_paper_relation",
                "high",
                f"{edge['edge_id']} links entities that never share a paper",
                edge_id=edge["edge_id"],
            )
        )
    return issues


def run(graph, sources_by_id, aliases=None, conflicts=None, query_result=None, threshold=0.8, relations_module=None):
    query_result = query_result or {"queries": [], "stats": {}}
    issues = []
    issues += check_entity_grounding(graph, sources_by_id)
    issues += check_relation_grounding(graph, sources_by_id)
    issues += check_duplicates(graph, aliases, conflicts)
    coverage_issues, coverage = check_coverage(graph, sources_by_id)
    issues += coverage_issues
    issues += check_queries(query_result)
    if relations_module is not None:
        issues += check_cross_paper_edges(graph, relations_module)
    for issue in graph.get("issues") or []:
        issues.append(_issue(issue.get("kind"), issue.get("severity", "low"), issue.get("detail")))

    penalty = sum(SEVERITY_WEIGHT.get(i.get("severity"), 1.0) for i in issues)
    base = max(len(graph["nodes"]), 1)
    score = max(0.0, 1.0 - penalty / (3.0 * base))
    by_kind, by_severity = {}, {}
    for issue in issues:
        by_kind[issue["kind"]] = by_kind.get(issue["kind"], 0) + 1
        by_severity[issue["severity"]] = by_severity.get(issue["severity"], 0) + 1
    passed = score >= threshold and not by_severity.get("high")
    summary = {
        "nodes": len(graph["nodes"]),
        "edges": len(graph["edges"]),
        "issues": len(issues),
        "by_kind": by_kind,
        "by_severity": by_severity,
        "coverage": round(coverage, 4),
        "answered_queries": (query_result.get("stats") or {}).get("answered", 0),
        "score": round(score, 4),
        "threshold": threshold,
        "passed": passed,
    }
    return {"summary": summary, "issues": issues}
