# Evidence index

Every claim in the draft should be checkable in one step.

| statement | evidence in the material | test / command | falsified if |
|---|---|---|---|
| "the library holds N records" | `matrix.json → works` | `cli.py prepare` | the count differs from the export |
| "group X has these members" | `matrix.works[*].group` | `pytest -k grouping` | a member's title contradicts the group |
| "no work in group X reports axis Y" | `matrix.works[*].dimensions[Y]` empty, `decisions.gaps[].evidence.empty_cell` | `gap_svg.svg` | any member's abstract states Y |
| "gap gNN came from these records" | `gaps[].evidence[].quote` + `gaps[].why` | `evidence_index.md` | the quote is not in that record |
| "these two works were compared because ..." | `decisions.comparisons[].why` + `evidence.works/dimension/values` | `result.json` | the two works share the reported value |
| "contribution cNN is shown in Figure 1" | `contributions[].evidence[]` | `contribution_svg.svg` | the figure does not exist in the material |
| "contribution cNN is only stated in a section" | `status == section_only` | `result.json` | the same text appears in a caption |
| "every requested contract field was filled" | `contract_completeness[field].status` + `.where` | `result.json` | a field is missing and `contract_uncertainty` is silent |
| "the deliverable is grader-ready" | `rubric_evidence[]` (4 entries with artifact + locator) | the resolver test in `tests/test_skill.py` | a locator does not resolve in the artifact it names |
| "every number in the prose is grounded" | `checks.by_kind.number_not_in_material == 0` | `cli.py check` | a number is absent from the material |
| "no filler openers" | `checks.by_kind.filler_opener == 0` | `cli.py check` | the phrase list fires |
| "the draft cites what it discusses" | `checks.by_kind.uncited_claim == 0` | `cli.py check` | a claim sentence has no `[n]` |

Support is judged by **title/venue/statement word overlap and regex-extracted dimensions** - there
is no semantic model in the loop.  That is why each support claim above points at the string that
produced it rather than at a similarity score.

Artefact map: `result.json`, `draft.md`, `self_report.md`, `references.bib`, `evidence_index.md`,
`gaps.json`, `matrix.json`, `matrix_svg.svg`, `gap_svg.svg`, `contribution_svg.svg`,
`coverage_svg.svg`, `demo/ab/benchmark.{json,md,svg}` (the last three are on the development
machine, not shipped in the grader bundle).
