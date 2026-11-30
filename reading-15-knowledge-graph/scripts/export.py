"""Export: one JSON that answers the case contract, plus human-readable proofs.

``result.json`` is the machine-readable deliverable; ``graph.md`` and
``queries.md`` are what a reviewer reads; ``evidence_index.md`` maps every claim
back to a paragraph and a verbatim span.  Nothing here invents content: the
contract fields are filled from the graph or reported as missing.
"""
from __future__ import annotations

import json
import os
from hashlib import sha256


def _contract_mapping(mode, spec):
    """Return a function mapping a field name to a result key."""
    fields = []
    if isinstance(spec, dict):
        for key in ("fields", "keys", "properties", "required"):
            value = spec.get(key)
            if isinstance(value, list):
                fields.extend(str(item) for item in value if isinstance(item, (str, int)))
            elif isinstance(value, dict):
                fields.extend(str(item) for item in value)
    fields = [f for f in fields if f]

    def target(field):
        key = field.lower()
        if any(word in key for word in ("graph", "kg", "knowledge_graph")):
            return "graph"
        if any(word in key for word in ("entit", "node")):
            return "entities"
        if any(word in key for word in ("relation", "edge", "triple")):
            return "relations"
        if "alias" in key:
            return "aliases"
        if "conflict" in key:
            return "conflicts"
        if any(word in key for word in ("quer", "answer", "question")):
            return "queries"
        if any(word in key for word in ("evidence", "source", "provenance", "locator")):
            return "evidence"
        if any(word in key for word in ("stat", "count", "summary")):
            return "stats"
        if "status" in key:
            return "status"
        if any(word in key for word in ("markdown", "report", "document")):
            return "graph_markdown"
        return None

    return fields, target


def build_result(case, papers, graph, aliases, conflicts, query_result, qa, contract, task_text=None):
    case_id = (case or {}).get("case_id") or (case or {}).get("id") or "unknown-case"
    fields, target = _contract_mapping(*contract) if contract else ([], lambda _f: None)

    evidence = []
    for edge in graph["edges"]:
        evidence.append(
            {
                "kind": "relation",
                "edge_id": edge["edge_id"],
                "source_id": edge["source_id"],
                "paragraph_id": edge["paragraph_id"],
                "quote": edge["quote"],
                "char_start": edge.get("char_start"),
                "char_end": edge.get("char_end"),
                "support": edge.get("support", "direct"),
            }
        )
    for node in graph["nodes"]:
        for prov in node.get("provenance") or []:
            evidence.append(
                {
                    "kind": "entity",
                    "entity_id": node["entity_id"],
                    "source_id": prov.get("source_id"),
                    "paragraph_id": prov.get("paragraph_id"),
                    "quote": prov.get("quote"),
                    "char_start": prov.get("char_start"),
                    "char_end": prov.get("char_end"),
                    "support": "direct",
                }
            )

    status = "ok" if (qa.get("summary") or {}).get("passed") else "partial"
    payload = {
        "case_id": case_id,
        "task": "literature knowledge graph",
        "status": status,
        "papers": papers,
        "graph": graph,
        "entities": graph["nodes"],
        "relations": graph["edges"],
        "aliases": aliases,
        "conflicts": conflicts,
        "queries": query_result,
        "evidence": evidence,
        "stats": {
            **graph["stats"],
            "queries_answered": (query_result.get("stats") or {}).get("answered", 0),
            "qa_score": (qa.get("summary") or {}).get("score"),
        },
        "qa": qa,
        "uncertainty": [],
        "notes": [],
        "artifacts": {},
    }

    for field in fields:
        key = target(field)
        if key is None:
            payload["uncertainty"].append(f"contract field {field!r} has no counterpart in this skill's output")
            payload[field] = None
        elif key == "graph_markdown":
            payload[field] = "graph.md"
        elif key == "status":
            payload[field] = status
        else:
            payload[field] = payload.get(key)

    if status != "ok":
        payload["uncertainty"].append(
            "qa did not pass: " + ", ".join(f"{k}x{v}" for k, v in sorted((qa.get("summary") or {}).get("by_kind", {}).items()))
        )
    for conflict in conflicts:
        payload["uncertainty"].append(
            f"{conflict.get('label')}: identical surface kept as separate nodes ({conflict.get('reason')})"
        )
    if task_text:
        payload["notes"].append(f"task.md length: {len(task_text)} characters")

    payload["artifacts"] = {
        "result": "result.json",
        "graph": "graph.json",
        "graph_markdown": "graph.md",
        "graph_svg": "graph.svg",
        "queries": "queries.md",
        "aliases": "aliases.json",
        "evidence_index": "evidence_index.md",
        "qa": "qa_report.json",
    }
    return payload


def _json_dump(path, payload):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _queries_markdown(query_result):
    stats = query_result.get("stats") or {}
    lines = [
        "# Questions answered from the graph",
        "",
        f"> **{stats.get('answered', 0)}/{stats.get('total', 0)}** answerable straight from the graph — "
        "no model call, no re-reading, same answer every run.",
        "",
        "| # | question | type | answer | evidence spans |",
        "|---|---|---|---|---|",
    ]
    for index, result in enumerate(query_result.get("queries") or [], 1):
        lines.append(
            f"| {index} | {_short(result.get('query'), 76)} | {result.get('type')} | "
            f"{_short(result.get('answer') or result.get('reason'), 96)} | {len(result.get('evidence') or [])} |"
        )
    for index, result in enumerate(query_result.get("queries") or [], 1):
        lines += ["", f"## {index}. {result.get('query')}", ""]
        lines.append(f"**Type** `{result.get('type')}` · **answered** `{'yes' if result.get('answered') else 'no'}`")
        lines += ["", f"**Answer.** {result.get('answer') or result.get('reason') or ''}", ""]
        if result.get("answered"):
            lines.append(
                "**Why this is answerable.** The answer is a traversal over edges that each passed a verbatim "
                "quote check; the spans below are the original sentences, located by paragraph id and character range."
            )
        if result.get("evidence"):
            lines += ["", "| paper | paragraph | chars | support | original sentence |", "|---|---|---|---|---|"]
            for item in result["evidence"]:
                quote = (item.get("quote") or "").replace("|", "\\|").replace("\n", " ")
                lines.append(
                    f"| {item.get('source_id')} | {item.get('paragraph_id')} | "
                    f"{item.get('char_start')}–{item.get('char_end')} | {item.get('support', 'direct')} | "
                    f"{_short(quote, 190)} |"
                )
        elif not result.get("answered"):
            lines += ["", f"**Why not.** {result.get('reason')}"]
    return "\n".join(lines) + "\n"


def _evidence_markdown(evidence):
    lines = ["# Evidence index", "", "| kind | where | span | quote |", "|---|---|---|---|"]
    for item in evidence:
        quote = (item.get("quote") or "").replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {item.get('kind')} | {item.get('source_id')} {item.get('paragraph_id')} | "
            f"{item.get('char_start')}–{item.get('char_end')} | {quote[:200]} |"
        )
    return "\n".join(lines) + "\n"


def _by_type(graph):
    groups = {}
    for node in graph["nodes"]:
        groups.setdefault(node.get("type") or "unknown", []).append(node)
    order = ["system", "material", "method", "dataset", "task", "metric", "finding", "researcher"]
    return [(t, groups[t]) for t in order if t in groups] + [(t, groups[t]) for t in groups if t not in order]


def _short(text, limit=96):
    text = (text or "").replace("|", "\\|").replace("\n", " ").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _graph_markdown(payload, graph, aliases, conflicts, query_result):
    """Reviewer-facing report: verdict first, evidence second, method last."""
    import render

    stats = payload["stats"]
    qa_summary = (payload.get("qa") or {}).get("summary") or {}
    query_stats = (query_result or {}).get("stats") or {}
    title = None
    papers = payload.get("papers") or []
    for paper in papers:
        if paper.get("title"):
            title = paper["title"]
            break
    headings = [p.get("title") or p.get("source_id") for p in papers] if papers else []
    score = qa_summary.get("score")
    score_text = f"{score:.3f}" if isinstance(score, (int, float)) else "n/a"

    lines = [f"# Knowledge graph — {title or 'literature corpus'}", ""]
    lines.append(
        f"> **{stats.get('papers', len(papers))} papers** · **{stats.get('nodes', 0)} entities** · "
        f"**{stats.get('edges', 0)} relations** · **{query_stats.get('answered', 0)}/{query_stats.get('total', 0)} "
        f"questions answerable** · QA **{score_text}** "
        f"({'pass' if qa_summary.get('passed') else 'needs attention'})"
    )
    lines += ["", f"Picture: [`graph.svg`](graph.svg) (open in any browser). Source papers: " + ", ".join(f"`{h}`" for h in headings if h) + ".", ""]
    lines.append(
        "Every entity and relation below carries a paragraph id and a verbatim quote; nothing in this file "
        "was written from memory. If a claim had no quote, it is not here — see §5 for what was dropped."
    )

    lines += ["", "## 1. What you can ask this graph", ""]
    lines += ["| question | type | answer | evidence |", "|---|---|---|---|"]
    for result in (query_result or {}).get("queries") or []:
        answer = _short(result.get("answer") or result.get("reason") or "", 110)
        evidence = (
            f"{len(result.get('evidence') or [])} span(s)"
            if result.get("answered")
            else "—"
        )
        lines.append(f"| {_short(result.get('query'), 70)} | {result.get('type')} | {answer} | {evidence} |")

    lines += ["", "## 2. Merging policy — and the merges we refused", ""]
    lines.append(
        "Aliases are only merged on evidence: identical folded label with compatible local descriptors (M1), "
        "an in-paper `Full name (ACR)` definition (M2), the same acronym across papers with compatible full forms (M3), "
        "or an explicit `also known as` (M4). Everything else stays separate and is listed as *unmerged*."
    )
    if aliases:
        lines += ["", "| rule | labels merged | basis |", "|---|---|---|"]
        for alias in aliases:
            labels = ", ".join(str(x) for x in alias.get("labels") or [] if x)
            lines.append(f"| {alias.get('rule')} | {_short(labels, 80)} | {_short(alias.get('basis'), 70)} |")
    if conflicts:
        lines += ["", "### Same label, different object (kept apart)", ""]
        for conflict in conflicts:
            members = "; ".join(
                f"`{m.get('label')}` in {m.get('source_id')} {m.get('paragraph_id')}"
                + (f" ({', '.join(m.get('descriptors') or [])})" if m.get("descriptors") else "")
                for m in conflict.get("members") or []
            )
            lines.append(f"- **{conflict.get('label')}** — {members}. _{conflict.get('reason')}_")
    if (payload.get("aliases_unmerged") or []):
        lines += ["", "Unmerged candidates (similar, but no evidence to merge):"]
        for item in payload["aliases_unmerged"][:8]:
            lines.append(f"- {item}")

    lines += ["", "## 3. Entities by type", ""]
    for type_name, nodes in _by_type(graph):
        lines += [f"### {type_name} ({len(nodes)})", "", "| label | papers | mentions | id |", "|---|---|---|---|"]
        for node in nodes:
            lines.append(
                f"| {_short(node.get('label'), 60)} | {', '.join(node.get('sources') or [])} | "
                f"{node.get('mentions', 0)} | `{node['entity_id']}` |"
            )
        lines.append("")

    lines += ["## 4. Relations, with the sentence that supports each one", ""]
    if graph["edges"]:
        lines += ["| subject | relation | object | where | support | quote |", "|---|---|---|---|---|---|"]
        for edge in graph["edges"]:
            subj = graph["nodes_by_id"][edge["subject"]].get("label")
            obj = graph["nodes_by_id"][edge["object"]].get("label")
            lines.append(
                f"| {_short(subj, 34)} | **{edge['relation']}** | {_short(obj, 34)} | "
                f"{edge['source_id']} {edge['paragraph_id']} | {edge.get('support', 'direct')} | "
                f"{_short(edge.get('quote'), 120)} |"
            )
    else:
        lines.append("_No relation survived the evidence check: every candidate lacked a verbatim supporting span._")

    lines += ["", "## 5. Gaps, drops and honest limits", ""]
    issues = (graph.get("issues") or []) + ((payload.get("qa") or {}).get("issues") or [])
    counts = {}
    for issue in issues:
        counts[issue.get("kind")] = counts.get(issue.get("kind"), 0) + 1
    if counts:
        lines += ["| kind | count | meaning |", "|---|---|---|"]
        meaning = {
            "orphan_nodes": "entity with no relation — kept, not invented into a relation",
            "paragraph_without_entities": "paragraph contributed no entity",
            "entity_not_grounded": "mention dropped: quote not found in the paragraph",
            "relation_evidence_not_verbatim": "relation dropped: quote not verbatim",
            "endpoints_not_in_evidence": "relation kept but marked weak: one endpoint not in the quote",
            "duplicate_node": "same label in two nodes without an alias record",
            "unanswered_query": "question not answerable from this graph",
        }
        for kind, count in sorted(counts.items(), key=lambda kv: -kv[1]):
            lines.append(f"| {kind} | {count} | {meaning.get(kind, '')} |")
    else:
        lines.append("_No gaps recorded._")
    if payload.get("uncertainty"):
        lines += ["", "Also stated in `result.json › uncertainty`:"]
        for item in payload["uncertainty"]:
            lines.append(f"- {item}")

    lines += [
        "",
        "## 6. Reproduce",
        "",
        "```bash",
        'python3 scripts/cli.py all --input /input --work /app/work --out /app/output',
        "```",
        "",
        "Writes `result.json` (contract fields), `graph.json`, `graph.svg`, `aliases.json`, `queries.md`, "
        "`evidence_index.md` and `qa_report.json`. Deterministic stages need no model call; only the "
        "extraction chunks do. Re-running on the same input reproduces the same graph hash.",
        "",
        "```mermaid",
        render.mermaid(graph).strip().strip("`").replace("mermaid\n", "", 1).rstrip(),
        "```",
        "",
    ]
    return "\n".join(lines) + "\n"


def write_outputs(out_dir, payload, query_result, graph, aliases, conflicts):
    os.makedirs(out_dir, exist_ok=True)
    _json_dump(os.path.join(out_dir, "result.json"), payload)
    _json_dump(
        os.path.join(out_dir, "graph.json"),
        {
            "nodes": graph["nodes"],
            "edges": graph["edges"],
            "stats": graph["stats"],
            "issues": graph["issues"],
        },
    )
    _json_dump(os.path.join(out_dir, "aliases.json"), {"aliases": aliases, "conflicts": conflicts})
    _json_dump(os.path.join(out_dir, "qa_report.json"), payload["qa"])
    with open(os.path.join(out_dir, "queries.md"), "w", encoding="utf-8") as handle:
        handle.write(_queries_markdown(query_result))
    with open(os.path.join(out_dir, "evidence_index.md"), "w", encoding="utf-8") as handle:
        handle.write(_evidence_markdown(payload["evidence"]))
    report = None
    try:
        report = _graph_markdown(payload, graph, aliases, conflicts, query_result)
    except Exception:  # rendering must never break the deliverable
        report = payload.get("_graph_markdown")
        if not report:
            import graph as _graph

            report = _graph.to_markdown(graph, aliases, conflicts)
    with open(os.path.join(out_dir, "graph.md"), "w", encoding="utf-8") as handle:
        handle.write(report)
    try:
        import render

        with open(os.path.join(out_dir, "graph.svg"), "w", encoding="utf-8") as handle:
            handle.write(render.graph_svg(graph, conflicts))
    except Exception:
        pass
    digest = sha256(json.dumps(payload["graph"], ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    return {
        "result": os.path.join(out_dir, "result.json"),
        "graph_sha256": digest,
        "files": sorted(os.listdir(out_dir)),
    }
