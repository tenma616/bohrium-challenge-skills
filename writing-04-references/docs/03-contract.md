# result.json contract

Emitted by `scripts/export.py`; every value is derived from the parse, the rewrite ledger, the
verification verdicts and the QA run of *this* invocation. Top-level keys:

`case_id`, `task`, `status`, `revised_markdown`, `references`, `reference_list`, `citation_map`,
`dedupe`, `merges`, `verification`, `numbering`, `changes`, `stats`, `sources`, `qa`, `qa_report`,
`uncertainty`, `notes`, `artifacts`, `rubric_evidence`, `self_report_markdown`, `contract_completeness`.

```jsonc
{
  "case_id": "demo-refs-gnss",
  "status": "ok",                       // ok only when QA passed
  "references": [{"number": 1, "work_id": "w001", "old_number": 1,
                  "rendered": "[1] Wang J., …", "merged_from": ["r001", "r002"]}],
  "citation_map": [{"sid": "s001", "status": "supported", "work_ids": ["w001"],
                    "score": 0.571, "shared_terms": ["gnss", "receivers"]}],
  "dedupe": {"records": 13, "works": 10, "merges": [...], "refused": [...], "stats": {...}},
  "verification": {"sentences": 12, "cited_sentences": 10, "supported": 7,
                   "weakly_supported": 3, "unsupported": 0, "support_rate": 0.7,
                   "doi_resolved": 0, "doi_unresolved": 0, "doi_not_checked": 10, "online": false},
  "qa": {"summary": {"issues": 0, "score": 1.0, "passed": true}, "issues": []},
  "changes": {"insertions": [...], "deletions": [], "markers": [...],
              "references": [...], "reference_decisions": [...], "notes": [...],
              "summary": {"insertions": 1, "deletions": 0, "deletions_note": "...",
                          "renumbered_markers": 11, "unchanged_markers": 8,
                          "reference_entries": 8, "kept_without_citation": 1,
                          "placement": {"sentence_end": 1}}},
  "rubric_evidence": {
    "anchored":  [{"criterion": "挂得对 / citation anchored at the claim clause",
                   "claim": "...", "artifact": "changes.json",
                   "locator": "sentence s009", "value": "..."}],
    "in_sync":   [{"criterion": "编得顺 / numbering stays in sync with the rebuilt list", "..." : "..."}],
    "deduped":   [{"criterion": "收得净 / duplicate records collected under named rules", "..." : "..."}],
    "supported": [{"criterion": "对得上 / the cited work actually supports the sentence", "..." : "..."}]
  },
  "contract_completeness": [{"field": "revised_markdown", "status": "filled",
                             "producer_key": "revised_markdown", "artefact": "revised.md",
                             "detail": "..."}],
  "uncertainty": ["10 DOI(s) were only checked structurally (offline); resolution needs --online",
                  "contract field 'x' is empty because ..."]
}
```

- `status` is `ok` only when QA passed; otherwise `partial` and `uncertainty` says which invariant failed.
- `rubric_evidence` has exactly one array per task criterion. Each element is a real record of this
  run, with a `locator` you can resolve in the named `artifact` (`sentence sNNN`, `reference N`,
  `merges[wXXX]`, `verdicts[sNNN]`, `dedupe[stats]`, `verification[summary]`).
- `contract_completeness` has one row per declared `output_contract.fields` entry. `status` is
  `filled`, `empty` (producer exists but had no material) or `not_produced` (no producer). Anything
  not `filled` is also named in `uncertainty` with the missing material — no silent nulls.
- Every citation decision (insert, renumber, rebuild, deliberately not cited) is in `changes` with
  `why` and machine-readable `evidence`; the same decisions are rendered as a Markdown table at the
  end of `revised.md` (`## 改动理由表 / Change rationale`).
- `support_rate` counts claim sentences whose cited work actually supports them; `weakly_supported`
  is reported separately and never rounded up.
- Every marker in `revised.md` must have an entry in `references`; every entry must be cited.
- `refused` is a first-class result: refusing to merge is a decision, and it is named.

Field mapping: if `case.json` declares `output_contract.fields`, known names are mapped
(`revised|manuscript|markdown` → `revised_markdown`, `reference_list|bibliography` → `reference_list`,
`dedupe|merge` → `merges`, `qa|quality` → `qa_report`, `self_report` → `self_report_markdown`,
`rubric*` → `rubric_evidence`, `completeness` → `contract_completeness`, `evidence|source` → evidence
index). Unknown names become `null` **and** a row in `contract_completeness` plus an explanation in
`uncertainty` — never guessed, never passed silently.
