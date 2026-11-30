"""Graph assembly: nodes + edges, validated before anyone reads it.

The graph is deliberately small and boring: a node list, an edge list, an
adjacency index, plus counts.  Everything a reviewer needs is attached to the
edge (quote, paragraph, offsets), so the graph is self-describing without a
second lookup.
"""
from __future__ import annotations

from anchors import fold


def build(nodes, edges, sources):
    nodes_by_id = {node["entity_id"]: node for node in nodes}
    issues = []

    kept = []
    for edge in edges:
        if edge["subject"] not in nodes_by_id:
            issues.append(
                {
                    "kind": "dangling_subject",
                    "severity": "high",
                    "detail": f"{edge.get('edge_id')} subject {edge['subject']} missing from nodes",
                }
            )
            continue
        if edge["object"] not in nodes_by_id:
            issues.append(
                {
                    "kind": "dangling_object",
                    "severity": "high",
                    "detail": f"{edge.get('edge_id')} object {edge['object']} missing from nodes",
                }
            )
            continue
        if edge["subject"] == edge["object"]:
            issues.append(
                {
                    "kind": "self_loop",
                    "severity": "medium",
                    "detail": f"{edge.get('edge_id')} links {edge['subject']} to itself",
                }
            )
        kept.append(edge)

    adjacency = {node_id: {"out": [], "in": []} for node_id in nodes_by_id}
    for edge in kept:
        adjacency[edge["subject"]]["out"].append(edge["edge_id"])
        adjacency[edge["object"]]["in"].append(edge["edge_id"])

    connected = {edge["subject"] for edge in kept} | {edge["object"] for edge in kept}
    orphans = [node_id for node_id in nodes_by_id if node_id not in connected]
    if orphans:
        issues.append(
            {
                "kind": "orphan_nodes",
                "severity": "low",
                "detail": f"{len(orphans)} entities have no relation: {', '.join(sorted(orphans)[:6])}",
            }
        )

    stats = {
        "nodes": len(nodes),
        "edges": len(kept),
        "sources_with_entities": len(
            {source for node in nodes_by_id.values() for source in node.get("sources") or []}
        ),
        "by_type": _count(nodes, "type"),
        "by_relation": _count(kept, "relation"),
        "direct_edges": sum(1 for e in kept if not e.get("indirect")),
        "weak_edges": sum(1 for e in kept if e.get("indirect")),
        "orphans": len(orphans),
        "papers": len({src.get("source_id") for src in sources}),
    }
    return {
        "nodes": sorted(nodes, key=lambda n: n["entity_id"]),
        "edges": kept,
        "adjacency": adjacency,
        "nodes_by_id": nodes_by_id,
        "stats": stats,
        "issues": issues,
    }


def _count(items, key):
    counts = {}
    for item in items:
        value = item.get(key) or "unknown"
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def neighbours(graph, entity_id):
    """Edges touching a node, split by direction."""
    adjacency = graph["adjacency"].get(entity_id) or {"out": [], "in": []}
    edges = {edge["edge_id"]: edge for edge in graph["edges"]}
    return {
        "outgoing": [edges[e] for e in adjacency["out"]],
        "incoming": [edges[e] for e in adjacency["in"]],
    }


def find_nodes(graph, label):
    """Resolve a user label to node ids through every surface form."""
    target = fold(label)
    hits = []
    for node in graph["nodes"]:
        forms = {fold(node.get("label") or "")}
        forms |= {fold(label) for label in node.get("labels") or []}
        forms |= {fold(form) for form in node.get("surface_forms") or []}
        if target in forms:
            hits.append(node)
    return hits


def shortest_path(graph, a, b, max_depth=3):
    """Breadth-first path between two nodes, using edges as undirected links."""
    if a == b:
        return [a]
    adjacency = {node: set() for node in graph["nodes_by_id"]}
    for edge in graph["edges"]:
        adjacency[edge["subject"]].add(edge["object"])
        adjacency[edge["object"]].add(edge["subject"])
    frontier = [(a, [a])]
    seen = {a}
    for _ in range(max_depth):
        next_frontier = []
        for node, path in frontier:
            for other in adjacency.get(node, ()):
                if other in seen:
                    continue
                if other == b:
                    return path + [other]
                seen.add(other)
                next_frontier.append((other, path + [other]))
        frontier = next_frontier
        if not frontier:
            break
    return []


def to_markdown(graph, aliases=None, conflicts=None):
    lines = ["# Knowledge graph", ""]
    stats = graph["stats"]
    lines.append(
        f"{stats['nodes']} entities, {stats['edges']} relations, "
        f"{stats['papers']} papers, {stats['direct_edges']} direct edges, {stats['weak_edges']} indirect."
    )
    lines += ["", "## Entities", "", "| id | type | label | papers | mentions |", "|---|---|---|---|---|"]
    for node in graph["nodes"]:
        label = (node.get("label") or "").replace("|", "\\|")
        lines.append(
            f"| `{node['entity_id']}` | {node['type']} | {label} | {', '.join(node.get('sources') or [])} | {node.get('mentions', 0)} |"
        )
    lines += ["", "## Relations", "", "| id | subject | relation | object | paper | paragraph | support |", "|---|---|---|---|---|---|---|"]
    for edge in graph["edges"]:
        subj = graph["nodes_by_id"][edge["subject"]]
        obj = graph["nodes_by_id"][edge["object"]]
        lines.append(
            f"| `{edge['edge_id']}` | {subj.get('label')} | {edge['relation']} | {obj.get('label')} | "
            f"{edge['source_id']} | {edge['paragraph_id']} | {edge.get('support', 'direct')} |"
        )
    if aliases:
        lines += ["", "## Alias decisions", "", "| rule | a | b | basis |", "|---|---|---|---|"]
        for alias in aliases:
            lines.append(
                f"| {alias.get('rule')} | {', '.join(str(x) for x in alias.get('labels') or [])} | "
                f"{alias.get('entity_id') or (alias.get('a'), alias.get('b'))} | {alias.get('basis')} |"
            )
    if conflicts:
        lines += ["", "## Refused merges", ""]
        for conflict in conflicts:
            members = "; ".join(
                f"{m.get('label')} ({m.get('source_id')} {m.get('paragraph_id')}, {', '.join(m.get('descriptors') or []) or 'no numbers'})"
                for m in conflict.get("members") or []
            )
            lines.append(f"- **{conflict.get('label')}** — {members}. {conflict.get('reason')}")
    return "\n".join(lines) + "\n"
