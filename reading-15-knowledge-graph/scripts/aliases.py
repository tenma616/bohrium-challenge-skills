"""Entity alignment: decide what is the same node, with evidence and refusals.

The rules form a ladder and each rung needs evidence:

* **M1 same surface** — folded labels are equal *and* an identity guard passes.
* **M2 acronym in one paper** — ``Full Name (ACR)`` in the same source.
* **M3 acronym across papers** — the same acronym is defined in the other paper
  with a similar full form.
* **M4 explicit alias** — the text says ``also known as`` / ``aka``.

Everything else stays separate.  A refusal is a first-class result: when two
mentions share a label but carry incompatible numeric descriptors (a 6-inch
wafer versus a 3-inch wafer), the nodes stay separate and a ``conflict`` record
explains why.  Reviewers care more about that than about a tidy graph.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from anchors import contains_surface, fold, locate_quote
from entities import descriptors, entity_key

IDENTITY_SENSITIVE = {"material", "dataset", "system"}
_INSTANCE_RE = re.compile(r"^(?:sample|specimen|device|wafer|batch|run|trial|lot|chip)\b", re.I)
_ACR_RE = re.compile(r"^[A-Z][A-Za-z0-9\-]{1,9}$")
_AKA_RE = re.compile(r"(?P<a>[A-Za-z0-9\-]{3,60})\s*\((?:also known as|aka|formerly)[\s:]+(?P<b>[A-Za-z0-9\-]{2,60})\)", re.I)


class _DSU:
    def __init__(self, n):
        self.parent = list(range(n))

    def find(self, i):
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, i, j):
        ri, rj = self.find(i), self.find(j)
        if ri != rj:
            self.parent[rj] = ri
            return True
        return False


def _similar(a, b):
    return SequenceMatcher(None, fold(a), fold(b)).ratio()


def _provenance(entity):
    return {
        "source_id": entity.get("source_id"),
        "paragraph_id": entity.get("paragraph_id"),
        "char_start": entity.get("char_start"),
        "char_end": entity.get("char_end"),
        "quote": entity.get("quote"),
        "verbatim": entity.get("verbatim", False),
    }


def _tokens(label):
    return {t for t in re.split(r"[^0-9a-z]+", fold(label)) if t}


def _full_forms_compatible(a, b):
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    shared = len(ta & tb)
    return shared / max(len(ta), len(tb)) >= 0.5 or _similar(a, b) >= 0.6


def _definition_pairs(sources_by_id, entities):
    """Pair acronym and expansion entities using the definition sentence itself."""
    from entities import _ACRONYM_DEF_RE, clean_phrase

    pairs = []
    definitions = []  # (source_id, acronym, full)
    for source in sources_by_id.values():
        for para in source.get("paragraphs") or []:
            text = para.get("text") or ""
            for match in _ACRONYM_DEF_RE.finditer(text):
                full = clean_phrase(match.group("full"))
                acr = match.group("acr")
                if not full:
                    continue
                definitions.append((source["source_id"], acr, full))
                ia = _find_mention(entities, source["source_id"], acr)
                ib = _find_mention(entities, source["source_id"], full)
                if ia is not None and ib is not None and ia != ib:
                    pairs.append((ia, ib, "M2"))
    # cross-paper: the same acronym, expansions compatible
    for i in range(len(definitions)):
        for j in range(i + 1, len(definitions)):
            s1, acr1, full1 = definitions[i]
            s2, acr2, full2 = definitions[j]
            if s1 == s2 or fold(acr1) != fold(acr2):
                continue
            if not _full_forms_compatible(full1, full2):
                continue
            ia = _find_mention(entities, s1, acr1)
            ib = _find_mention(entities, s2, acr2)
            if ia is not None and ib is not None and ia != ib:
                pairs.append((ia, ib, "M3"))
            fa = _find_mention(entities, s1, full1)
            fb = _find_mention(entities, s2, full2)
            if fa is not None and fb is not None and fa != fb and _full_forms_compatible(full1, full2):
                pairs.append((fa, fb, "M3"))
    return pairs


def cluster(entities, sources_by_id):
    """Build nodes from grounded entity mentions."""
    entities = [e for e in entities if e]
    dsu = _DSU(len(entities))
    merges = []
    conflicts = []

    def describe(index):
        entity = entities[index]
        return {
            "label": entity.get("label"),
            "source_id": entity.get("source_id"),
            "paragraph_id": entity.get("paragraph_id"),
            "quote": entity.get("quote"),
            "descriptors": sorted(descriptors(mention_sentence(sources_by_id, entity))),
        }

    # ---- M1: identical folded label, guarded for identity-sensitive types
    groups = {}
    for index, entity in enumerate(entities):
        groups.setdefault((entity.get("type"), fold(entity.get("label"))), []).append(index)
    for (etype, _label_folded), members in groups.items():
        if len(members) < 2:
            continue
        labels = {fold(entities[i].get("label")) for i in members}
        instance = any(_INSTANCE_RE.match(entities[i].get("label") or "") for i in members)
        if etype in IDENTITY_SENSITIVE and instance and len(labels) == 1:
            # mentions of one instance inside a paper are the same object; only the
            # cross-paper identity needs evidence, so merge per source and compare
            # sources against each other.
            by_source = {}
            for index in members:
                by_source.setdefault(entities[index].get("source_id"), []).append(index)
            descriptor_sets = {
                index: descriptors(mention_sentence(sources_by_id, entities[index])) for index in members
            }
            conflicting = _descriptor_conflict(descriptor_sets)
            for source_id, group in sorted(by_source.items(), key=lambda kv: str(kv[0])):
                anchor = group[0]
                for other in group[1:]:
                    if dsu.union(anchor, other):
                        merges.append(
                            {
                                "a": anchor,
                                "b": other,
                                "rule": "M1",
                                "basis": f"M1: identical surface {entities[anchor].get('label')!r} inside {source_id}",
                            }
                        )
            if conflicting:
                conflicts.append(
                    {
                        "kind": "same_name_different_object",
                        "label": entities[members[0]].get("label"),
                        "type": etype,
                        "members": _unique_members(describe(i) for i in members),
                        "reason": "identical label but incompatible numeric descriptors",
                        "evidence": [_provenance(entities[i]) for i in members],
                        "resolution": "keep_separate",
                    }
                )
            continue
        anchor = members[0]
        for other in members[1:]:
            if dsu.union(anchor, other):
                merges.append(
                    {
                        "a": anchor,
                        "b": other,
                        "rule": "M1",
                        "basis": (
                            f"M1: identical surface {entities[anchor].get('label')!r} in "
                            f"{entities[anchor].get('source_id')} and {entities[other].get('source_id')}"
                        ),
                    }
                )

    # ---- M2/M3: acronym definitions
    for a, b, rule in _definition_pairs(sources_by_id, entities):
        if dsu.find(a) == dsu.find(b):
            continue
        if dsu.union(a, b):
            merges.append(
                {
                    "a": a,
                    "b": b,
                    "rule": rule,
                    "basis": f"{rule}: definition links {entities[a].get('label')!r} and {entities[b].get('label')!r}",
                }
            )

    # ---- M4: explicit alias sentences
    for source in sources_by_id.values():
        for para in source.get("paragraphs") or []:
            for match in _AKA_RE.finditer(para.get("text") or ""):
                left, right = match.group("a"), match.group("b")
                ia = _find_mention(entities, source["source_id"], left)
                ib = _find_mention(entities, source["source_id"], right)
                if ia is None or ib is None or dsu.find(ia) == dsu.find(ib):
                    continue
                if dsu.union(ia, ib):
                    merges.append(
                        {
                            "a": ia,
                            "b": ib,
                            "rule": "M4",
                            "basis": f"explicit alias sentence in {source['source_id']} {para.get('paragraph_id')}",
                        }
                    )

    # ---- materialise nodes
    # A merge is only a *decision* worth showing when it joins distinct surfaces or
    # distinct papers; deduplicating "sample A" against "sample A" is bookkeeping,
    # not something a reviewer should have to read.
    kept, seen_merges = [], set()
    for merge in merges:
        a, b = entities[merge["a"]], entities[merge["b"]]
        same_surface = fold(a.get("label")) == fold(b.get("label"))
        same_source = a.get("source_id") == b.get("source_id")
        if merge.get("rule") == "M1" and same_surface and same_source:
            continue
        key = (
            merge.get("rule"),
            tuple(sorted((fold(a.get("label")), fold(b.get("label"))))),
            tuple(sorted((str(a.get("source_id")), str(b.get("source_id"))))),
        )
        if key in seen_merges:
            continue
        seen_merges.add(key)
        kept.append(merge)
    merges = kept

    by_root = {}
    for index in range(len(entities)):
        by_root.setdefault(dsu.find(index), []).append(index)

    nodes = []
    alias_records = []
    node_of_mention = {}
    conflict_members = set()
    for conflict in conflicts:
        for member in conflict.get("members") or []:
            conflict_members.add((member.get("source_id"), fold(member.get("label"))))

    for root, members in by_root.items():
        members_sorted = sorted(
            members,
            key=lambda i: (str(entities[i].get("source_id")), str(entities[i].get("paragraph_id"))),
        )
        primary = entities[members_sorted[0]]
        type_name = primary.get("type")
        label = primary.get("label")
        split = any(
            (entities[i].get("source_id"), fold(entities[i].get("label"))) in conflict_members for i in members
        )
        if split:
            node_id = f"{entity_key(label, type_name)}:{primary.get('source_id')}"
        else:
            node_id = entity_key(label, type_name)
        node = {
            "entity_id": node_id,
            "label": label,
            "type": type_name,
            "surface_forms": sorted({entities[i].get("surface") or entities[i].get("label") for i in members}),
            "labels": sorted({entities[i].get("label") for i in members}),
            "sources": sorted({entities[i].get("source_id") for i in members}),
            "mentions": len(members),
            "provenance": [_provenance(entities[i]) for i in members_sorted],
            "rules": sorted({entities[i].get("rule") or "model" for i in members}),
        }
        nodes.append(node)
        for index in members:
            node_of_mention[(entities[index].get("source_id"), fold(entities[index].get("label")))] = node_id
            for alias in entities[index].get("aliases") or []:
                node_of_mention[(entities[index].get("source_id"), fold(alias))] = node_id

    seen_aliases = set()
    for merge in merges:
        a, b = merge["a"], merge["b"]
        ea, eb = entities[a], entities[b]
        key = (
            merge["rule"],
            tuple(sorted((fold(ea.get("label")), fold(eb.get("label"))))),
            tuple(sorted((str(ea.get("source_id")), str(eb.get("source_id"))))),
        )
        if key in seen_aliases:
            continue
        seen_aliases.add(key)
        na = node_of_mention.get((ea.get("source_id"), fold(ea.get("label"))))
        nb = node_of_mention.get((eb.get("source_id"), fold(eb.get("label"))))
        alias_records.append(
            {
                "alias_id": f"A{len(alias_records) + 1:03d}",
                "entity_id": na if na == nb else None,
                "a": na,
                "b": nb,
                "rule": merge["rule"],
                "basis": merge["basis"],
                "labels": sorted({ea.get("label"), eb.get("label")}),
                "sources": [ea.get("source_id"), eb.get("source_id")],
                "evidence": [_provenance(ea), _provenance(eb)],
            }
        )

    issues = []
    for conflict in conflicts:
        issues.append(
            {
                "kind": "same_name_different_object",
                "severity": "medium",
                "detail": f"{conflict['label']} kept as separate nodes",
            }
        )
    unmerged = _unmerged_candidates(nodes)
    return {
        "nodes": nodes,
        "aliases": alias_records,
        "conflicts": conflicts,
        "unmerged": unmerged,
        "issues": issues,
        "node_of_mention": node_of_mention,
    }


def source_text(sources_by_id, entity):
    source = sources_by_id.get(entity.get("source_id")) or {}
    for para in source.get("paragraphs") or []:
        if para.get("paragraph_id") == entity.get("paragraph_id"):
            return para.get("text") or ""
    return ""


_SENT_SPLIT = re.compile(r"(?<=[.!?。！？])\s+")


def mention_sentence(sources_by_id, entity, pad=40):
    """A narrow window around the mention — identity evidence must be local.

    A paragraph-wide window smears other entities' numbers onto this mention: in
    ``… 6-inch wafer sample A`` the material ``TFLN`` would inherit ``6-inch`` and
    be split for no reason.  A 40-character window keeps the numbers attached to
    the mention itself (``6-inch wafer sample A``) and drops the rest of the
    sentence (``drive voltage of 1.8 V``), which matters when two papers report
    different devices of the same class.
    """
    text = source_text(sources_by_id, entity)
    if not text:
        return ""
    start = entity.get("char_start")
    end = entity.get("char_end")
    if start is None or end is None:
        return text
    return text[max(0, start - pad) : min(len(text), end + pad)]


def _unique_members(members):
    """One row per (paper, paragraph, quote): duplicates add noise, not evidence."""
    seen, out = set(), []
    for member in members:
        key = (member.get("source_id"), member.get("paragraph_id"), member.get("quote"))
        if key in seen:
            continue
        seen.add(key)
        out.append(member)
    return out


def _descriptor_conflict(descriptor_sets):
    """True when two mentions disagree on a like-for-like numeric descriptor."""
    items = [v for v in descriptor_sets.values() if v]
    if len(items) < 2:
        return False
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            for left in items[i]:
                for right in items[j]:
                    unit_l = re.sub(r"^[\d.]+", "", left)
                    unit_r = re.sub(r"^[\d.]+", "", right)
                    if unit_l and unit_l == unit_r and left != right:
                        return True
    return False


def _find_mention(entities, source_id, label):
    target = fold(label)
    for index, entity in enumerate(entities):
        if entity.get("source_id") != source_id:
            continue
        if fold(entity.get("label")) == target or fold(entity.get("surface")) == target:
            return index
    return None


def _unmerged_candidates(nodes):
    """Similar labels that were *not* merged — surfaced for human review."""
    out = []
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            a, b = nodes[i], nodes[j]
            if a["type"] != b["type"]:
                continue
            ratio = _similar(a["label"], b["label"])
            if ratio >= 0.88:
                out.append(
                    {
                        "a": a["entity_id"],
                        "b": b["entity_id"],
                        "labels": [a["label"], b["label"]],
                        "similarity": round(ratio, 3),
                        "reason": "labels similar but no definition evidence; not merged",
                    }
                )
    return out


def dumpable(node_of_mention):
    """JSON-safe view of the mention index (tuple keys cannot be serialised)."""
    return {f"{source}\u0001{label}": value for (source, label), value in node_of_mention.items()}


def loadable(payload):
    """Rebuild tuple keys from a JSON payload written by :func:`dumpable`."""
    return {tuple(key.split("\u0001")): value for key, value in (payload or {}).items()}


def resolve_label(node_of_mention, source_id, label):
    """Map a relation endpoint label to its node id."""
    return node_of_mention.get((source_id, fold(label)))


def evidence_ok(quote, text):
    """A quote is acceptable when it is verbatim text of the paragraph."""
    if not quote:
        return False
    return locate_quote(quote, text)["found"] or contains_surface(text, quote)
