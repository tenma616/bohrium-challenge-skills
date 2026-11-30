# Approach

## The problem

A knowledge graph over papers is easy to fake: extract a few hundred noun phrases,
link whatever co-occurs, and the picture looks impressive while nothing in it can
be checked. The topic asks for the opposite — assertions that are individually
checkable, evidence that is minimal, and a provenance chain that survives review.

So the design starts from the checks, not from the extraction.

## Pipeline

```
corpus  →  chunks  →  [model: entities]  →  grounding  →  alias ladder
                          [model: relations]  →  evidence checks  →  graph
                                                                     ↓
                                                    queries ← graph → qa → export
```

1. **Read** (`materials.py`). `corpus-manifest.json` names the papers; the two
   `*-material.json` files hold their paragraphs; `material.json` repeats them and
   is deduplicated with a recorded `duplicate_material_view` issue. Paragraph ids
   come from the material itself (`S1-P3`), never from a counter.
2. **Chunk** (`entities.py:candidate_chunks`). Paragraphs are grouped to a character
   budget; each line keeps its `[S1 S1-P3 Section]` prefix so a model reply can be
   grounded without a second lookup.
3. **Extract**. Two passes: entities, then relations (the relation prompt gets the
   entity labels the first pass found). Both are normalised and grounded before use.
4. **Ground** (`anchors.py`). `locate_quote` folds whitespace and unicode, finds the
   quote, and maps the match back to original character offsets. A quote that is not
   found is not repaired — the mention is dropped with `entity_not_grounded`.
5. **Align** (`aliases.py`). Four rules, each needing evidence: M1 identical surface
   (guarded by local numeric descriptors), M2 definition inside one paper, M3 the
   same acronym defined compatibly in the other paper, M4 an explicit `aka` sentence.
   Anything else stays separate; near-misses are listed in `unmerged`.
6. **Relate** (`relations.py`). Endpoints must resolve through the alias layer, the
   quote must be verbatim, and both endpoints must occur in the quote to count as
   `support=direct`. Otherwise the edge is `weak` — kept, but labelled.
7. **Query** (`query.py`). Questions are answered from the graph alone: no model, no
   general knowledge. Unanswerable questions are recorded as such.
8. **Check** (`qa.py`). Six checks mirror the four topic criteria; the score and the
   issue list are exported, so a bad graph ships with its diagnosis attached.

## Decisions and why

**Character offsets instead of page numbers.** The task supplies JATS paragraph
text, not PDFs; the honest locator is `source_id + paragraph_id + char range`. The
offset is computed against the paragraph as supplied, and `evidence_index.md` shows
the span next to the quote.

**Deterministic entities first, model second.** Acronym definitions, `sample X`
mentions and metric phrases are read off the text with regexes. They are cheap,
reproducible, and they give the alias layer a stable backbone. The model pass only
adds what regex cannot, and everything it adds is grounded the same way.

**Descriptor windows, not paragraphs.** Identity evidence must be local. Computing
`6-inch` from the whole paragraph made `TFLN` inherit the wafer size and split a
material that is the same in both papers. A ±40 character window keeps
`6-inch wafer sample A` together and drops `drive voltage of 1.8 V` when it is not
attached to the mention.

**Instance-only identity guard.** Only instance-shaped labels (`sample A`,
`device 3`) are allowed to be split by numeric descriptors. Generic classes
(`Mach-Zehnder modulator`) merge across papers even when the two papers report
different voltages — the difference belongs in an edge or a note, not in a duplicate
node.

**Refusal is a result.** `same_name_different_object` with both descriptor sets and
both paragraphs is more useful to a reviewer than a tidy graph, and the topic says so
explicitly.

**Queries are part of the deliverable.** The topic asks for at least three real
queries. `suggest_queries` picks questions the graph can actually answer (the
conflict question first, then the highest-degree entities) so the queries cannot
silently drift away from what was built.

## What the pipeline does not do

No coreference beyond acronyms and explicit aliases, no cross-document synthesis, no
signing or registration of nanopublications. Those are listed again in
`05-limitations.md`.
