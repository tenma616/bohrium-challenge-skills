"""Prompts for the two model calls this Skill can make.

The model is never asked to produce the graph directly.  It is asked for a
small, checkable structure (entities; then relations) per paragraph chunk, and
everything it returns is re-validated against the paragraph text by
``apply.py`` / ``qa.py``.  A model answer that cannot be grounded is discarded,
not trusted.
"""
from __future__ import annotations

ENTITY_SCHEMA = """{
  "entities": [
    {
      "label": "canonical label as written in the paper",
      "surface": "the exact string that appears in the paragraph",
      "type": "researcher|material|method|task|metric|dataset|finding|system",
      "paragraph_id": "which paragraph it appears in",
      "quote": "verbatim sentence (<= 300 chars) containing the surface",
      "aliases": ["other surface forms used in this paragraph, if any"]
    }
  ]
}"""

RELATION_SCHEMA = """{
  "relations": [
    {
      "subject": "entity label",
      "object": "entity label",
      "type": "uses|measures|evaluates_on|improves|outperforms|compares_with|supports|contradicts|part_of|trained_on|applied_to",
      "direction": "subject_to_object",
      "paragraph_id": "which paragraph states it",
      "quote": "verbatim sentence (<= 300 chars) that states the relation",
      "conditions": {"dataset": "", "sample": "", "setting": "", "metric": ""}
    }
  ]
}"""

SYSTEM = (
    "You extract evidence-anchored knowledge graph fragments from scientific "
    "paragraphs. You never use outside knowledge, you never merge two papers' "
    "conditions or numbers, and every item you emit must quote the source text "
    "verbatim."
)

ENTITY_RULES = """Rules for entities:
1. Only entities that literally appear in the supplied paragraphs, with the exact surface string.
2. A surface string must be a contiguous substring of its paragraph; do not paraphrase, translate or complete it.
3. Type must be one of the eight allowed types; pick 'material' for physical samples, 'dataset' for data collections, 'system' for named devices or model instances.
4. Include an acronym entity only when the paragraph defines it, e.g. 'thin film LiNbO3 (TFLN)'.
5. Do not add a generic concept that the paragraph only implies.
6. If a paragraph names a sample without saying which physical sample it is, keep the label generic and let the caller mark uncertainty.
7. Respond with JSON only matching the schema."""

RELATION_RULES = """Rules for relations:
1. Both subject and object must be entities you listed for the same source, with the same labels.
2. The quote must contain both surfaces (or an acronym defined in the same paragraph).
3. Use only the allowed relation types; never invent 'related_to'.
4. Record direction explicitly; 'outperforms' means subject is better than object.
5. Put dataset/sample/setting/metric values that limit the claim into conditions; if the paper states none, leave them empty.
6. Never combine a number from one paper with a method from another paper in the same relation.
7. Reported claims ('X et al. reported ...') must be kept separate from the authors' own findings: keep the quote and let the caller mark the evidence as reported.
8. If a relation is only suggested, do not emit it.
9. Respond with JSON only matching the schema."""


def _doc_header(sources_meta):
    lines = ["Corpus:"]
    for meta in sources_meta or []:
        lines.append(
            f"- {meta.get('source_id')}: {meta.get('title') or 'untitled'} "
            f"(doi {meta.get('doi') or 'unknown'}, licence {meta.get('license') or 'unknown'})"
        )
    return "\n".join(lines)


def build_entity_prompt(chunk, sources_meta, part=1, parts=1):
    header = _doc_header(sources_meta)
    return (
        f"{SYSTEM}\n\n{header}\n\n"
        f"Paragraph chunk {part}/{parts}. Each line starts with [source_id paragraph_id section].\n\n"
        f"{chunk}\n\n"
        f"{ENTITY_RULES}\n\nSchema:\n{ENTITY_SCHEMA}\n"
    )


def build_relation_prompt(chunk, entity_labels, sources_meta, part=1, parts=1):
    header = _doc_header(sources_meta)
    labels = ", ".join(sorted(entity_labels)) if entity_labels else "(none)"
    return (
        f"{SYSTEM}\n\n{header}\n\n"
        f"Paragraph chunk {part}/{parts}. Each line starts with [source_id paragraph_id section].\n\n"
        f"{chunk}\n\n"
        f"Entities already accepted for this corpus: {labels}\n\n"
        f"{RELATION_RULES}\n\nSchema:\n{RELATION_SCHEMA}\n"
    )


def build_retry_prompt(base_prompt, problems):
    bullets = "\n".join(f"- {p}" for p in problems)
    return (
        f"{base_prompt}\n\nThe previous answer was rejected for these reasons:\n{bullets}\n"
        "Answer again with JSON only; fix every listed problem.\n"
    )
