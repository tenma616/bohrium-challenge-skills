"""Queries: can the graph answer a question, with evidence, without a model?

The topic requires at least three real queries plus their evidence.  Queries here
are answered from the graph alone — no model call, no guesswork — and each answer
carries the edges it came from, so the reader can check it.
"""
from __future__ import annotations

import re

from anchors import fold
from graph import find_nodes, neighbours, shortest_path

QUERY_TYPES = ("papers", "relations", "path", "aliases", "compare", "entity")

_PAPERS_RE = re.compile(r"(?:which|what)\s+(?:papers?|documents?|sources?)|papers?\s+(?:mention|about)|出现在哪(?:篇|些)", re.I)
_RELATIONS_RE = re.compile(r"(?:how|what)\s+(?:is|are)?\s*.{0,40}(?:related|relation|connected)|relations?\s+of|与.{0,20}的?关系", re.I)
_PATH_RE = re.compile(r"(?:path|connection|link)\s+between|between\s+(.+?)\s+and\s+(.+)|之间", re.I)
_ALIAS_RE = re.compile(r"(?:alias|same\s+as|also\s+known\s+as|别名|同一)", re.I)
_COMPARE_RE = re.compile(r"(?:compare|difference|differ|agree|consisten)|差(?:异|别)|是否一致", re.I)
_SAME_RE = re.compile(r"(?:same|identical)\s+(?:object|sample|device|entity|thing)|是(?:否)?同一", re.I)


def classify(query):
    # order matters: "is X the same object in both papers" mentions papers but asks
    # for a comparison, so compare and path are checked before the papers pattern
    if _PATH_RE.search(query):
        return "path"
    if _COMPARE_RE.search(query) or _SAME_RE.search(query):
        return "compare"
    if _ALIAS_RE.search(query):
        return "aliases"
    if _PAPERS_RE.search(query):
        return "papers"
    if _RELATIONS_RE.search(query):
        return "relations"
    return "entity"


def _tokens(query):
    """Candidate entity labels mentioned in a query, longest first."""
    words = re.findall(r"[A-Za-z][A-Za-z0-9\-]*(?:\s+[A-Za-z][A-Za-z0-9\-]*)*", query)
    words = sorted({w.strip() for w in words if len(w.strip()) >= 3}, key=len, reverse=True)
    return words


def _resolve(query, graph):
    """Find nodes whose surface forms appear in the query, longest match first."""
    folded = fold(query)
    hits = []
    for node in graph["nodes"]:
        forms = [node.get("label") or ""] + list(node.get("labels") or []) + list(node.get("surface_forms") or [])
        for form in forms:
            if not form:
                continue
            if fold(form) and fold(form) in folded:
                hits.append((len(form), node))
                break
    hits.sort(key=lambda pair: -pair[0])
    return [node for _, node in hits]


def _evidence_edges(graph, edges):
    out = []
    for edge in edges:
        out.append(
            {
                "edge_id": edge["edge_id"],
                "subject": graph["nodes_by_id"][edge["subject"]]["label"],
                "relation": edge["relation"],
                "object": graph["nodes_by_id"][edge["object"]]["label"],
                "source_id": edge["source_id"],
                "paragraph_id": edge["paragraph_id"],
                "quote": edge["quote"],
                "char_start": edge.get("char_start"),
                "char_end": edge.get("char_end"),
                "support": edge.get("support", "direct"),
            }
        )
    return out


def answer(query, graph, aliases=None, conflicts=None):
    """Answer one query.  Unknown entities are reported as unanswerable, not guessed."""
    kind = classify(query)
    nodes = _resolve(query, graph)
    aliases = aliases or []
    conflicts = conflicts or []

    if kind == "papers":
        if not nodes:
            return _unanswered(query, kind, "no entity from the graph appears in this query")
        node = nodes[0]
        return {
            "query": query,
            "type": kind,
            "answered": True,
            "answer": f"{node['label']} is mentioned in {', '.join(node.get('sources') or [])}.",
            "nodes": [node["entity_id"]],
            "evidence": [
                {
                    "source_id": prov.get("source_id"),
                    "paragraph_id": prov.get("paragraph_id"),
                    "quote": prov.get("quote"),
                    "char_start": prov.get("char_start"),
                    "char_end": prov.get("char_end"),
                }
                for prov in node.get("provenance") or []
            ],
            "edges": [],
        }

    if kind == "relations":
        if not nodes:
            return _unanswered(query, kind, "no entity from the graph appears in this query")
        node = nodes[0]
        bundle = neighbours(graph, node["entity_id"])
        edges = bundle["outgoing"] + bundle["incoming"]
        if not edges:
            return _unanswered(query, kind, f"{node['label']} has no relations in the graph", nodes=[node["entity_id"]])
        parts = [
            f"{graph['nodes_by_id'][e['subject']]['label']} {e['relation']} {graph['nodes_by_id'][e['object']]['label']}"
            for e in edges
        ]
        return {
            "query": query,
            "type": kind,
            "answered": True,
            "answer": f"{node['label']}: " + "; ".join(parts),
            "nodes": [node["entity_id"]],
            "edges": [e["edge_id"] for e in edges],
            "evidence": _evidence_edges(graph, edges),
        }

    if kind == "path":
        if len(nodes) < 2:
            return _unanswered(query, kind, "the query does not name two entities from the graph")
        a, b = nodes[0], nodes[1]
        path = shortest_path(graph, a["entity_id"], b["entity_id"])
        if not path:
            return _unanswered(
                query,
                kind,
                f"no path of length <= 3 between {a['label']} and {b['label']}",
                nodes=[a["entity_id"], b["entity_id"]],
            )
        labels = [graph["nodes_by_id"][node_id]["label"] for node_id in path]
        edges = [
            edge
            for edge in graph["edges"]
            if {edge["subject"], edge["object"]} <= set(path)
        ]
        return {
            "query": query,
            "type": kind,
            "answered": True,
            "answer": " -> ".join(labels),
            "nodes": path,
            "edges": [e["edge_id"] for e in edges],
            "evidence": _evidence_edges(graph, edges),
        }

    if kind == "aliases":
        if nodes:
            node = nodes[0]
            related = [a for a in aliases if a.get("entity_id") == node["entity_id"] or node["entity_id"] in (a.get("a"), a.get("b"))]
            if not related:
                return _unanswered(query, kind, f"{node['label']} has no alias evidence", nodes=[node["entity_id"]])
            forms = sorted({label for alias in related for label in (alias.get("labels") or []) if label})
            evidence = [
                {
                    "source_id": prov.get("source_id"),
                    "paragraph_id": prov.get("paragraph_id"),
                    "quote": prov.get("quote"),
                }
                for alias in related
                for prov in alias.get("evidence") or []
            ]
            return {
                "query": query,
                "type": kind,
                "answered": True,
                "answer": f"{node['label']} <=> " + ", ".join(forms),
                "nodes": [node["entity_id"]],
                "edges": [],
                "evidence": evidence,
            }
        return _unanswered(query, kind, "the query does not name an entity from the graph")

    if kind == "compare":
        if not nodes:
            return _unanswered(query, kind, "the query does not name an entity from the graph")
        node = nodes[0]
        related = [c for c in conflicts if fold(c.get("label")) == fold(node.get("label"))]
        if related:
            conflict = related[0]
            described = "; ".join(
                f"{m.get('source_id')} {m.get('paragraph_id')}: {', '.join(m.get('descriptors') or []) or 'no numbers'}"
                for m in conflict.get("members") or []
            )
            return {
                "query": query,
                "type": kind,
                "answered": True,
                "answer": f"{node['label']} is NOT the same object across papers ({described}); kept separate.",
                "nodes": [node["entity_id"]],
                "edges": [],
                "evidence": conflict.get("evidence") or [],
            }
        edges = neighbours(graph, node["entity_id"])["outgoing"]
        if not edges:
            return _unanswered(query, kind, f"nothing to compare for {node['label']}", nodes=[node["entity_id"]])
        return {
            "query": query,
            "type": kind,
            "answered": True,
            "answer": f"{node['label']} participates in {len(edges)} relations; see edges.",
            "nodes": [node["entity_id"]],
            "edges": [e["edge_id"] for e in edges],
            "evidence": _evidence_edges(graph, edges),
        }

    # entity lookup
    if not nodes:
        return _unanswered(query, kind, "no entity in the graph matches this query")
    node = nodes[0]
    return {
        "query": query,
        "type": "entity",
        "answered": True,
        "answer": f"{node['label']} ({node['type']}), mentioned in {', '.join(node.get('sources') or [])}.",
        "nodes": [node["entity_id"]],
        "edges": [],
        "evidence": [
            {
                "source_id": prov.get("source_id"),
                "paragraph_id": prov.get("paragraph_id"),
                "quote": prov.get("quote"),
                "char_start": prov.get("char_start"),
                "char_end": prov.get("char_end"),
            }
            for prov in node.get("provenance") or []
        ],
    }


def _unanswered(query, kind, reason, nodes=None):
    return {
        "query": query,
        "type": kind,
        "answered": False,
        "answer": f"not answerable from this graph: {reason}",
        "reason": reason,
        "nodes": nodes or [],
        "edges": [],
        "evidence": [],
    }


def suggest_queries(graph, conflicts=None, limit=4):
    """Pick questions this graph can actually answer, hardest first."""
    conflicts = conflicts or []
    suggestions = []
    if conflicts:
        label = conflicts[0].get("label")
        suggestions.append(f"Is {label} the same object in both papers?")
    best = sorted(graph["nodes"], key=lambda n: -len(graph["adjacency"].get(n["entity_id"], {}).get("out", [])))
    for node in best:
        if len(graph["adjacency"].get(node["entity_id"], {}).get("out", [])) < 2:
            continue
        suggestions.append(f"What is related to {node['label']}?")
        suggestions.append(f"Which papers mention {node['label']}?")
    seen, out = set(), []
    for query in suggestions:
        if query in seen:
            continue
        seen.add(query)
        out.append(query)
    return out[:limit]


def run_all(queries, graph, aliases=None, conflicts=None):
    results = [answer(query, graph, aliases, conflicts) for query in queries]
    answered = sum(1 for r in results if r.get("answered"))
    return {
        "queries": results,
        "stats": {
            "total": len(results),
            "answered": answered,
            "unanswered": len(results) - answered,
            "answer_rate": round(answered / len(results), 4) if results else 0.0,
        },
    }
