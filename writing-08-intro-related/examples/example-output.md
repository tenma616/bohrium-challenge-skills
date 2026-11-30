# Example output (illustrative)

A real run writes all of these; the snippet shows the shape of the grader-facing keys.
Numbers here are illustrative - `demo/out/result.json` holds a full real run.

```json
{
  "case_id": "example-001",
  "status": "ok",
  "draft": {"markdown": "## 1 Background\n\nLow-cost receivers drift with temperature [1]..."},
  "gaps": [{"gap_id": "g01", "kind": "unreported_axis",
            "statement": "None of the 2 data and benchmarks work(s) reports a method.",
            "why": "coverage[method][data] == 0: none of the 2 works in this group reports the method, so the cell is empty",
            "evidence": [{"rid": "r006", "quote": "..."}, {"rid": "r007", "quote": "..."}],
            "addressed_by": ["c02"]}],
  "contributions": [{"cid": "c02", "status": "mapped",
                     "evidence": [{"kind": "table", "id": "table-1"}]}],
  "decisions": {
    "placement_rule": "one paragraph per approach group; inside a group, compare on the first priority axis (method > data > metric > problem) that at least two members report with differing values; ...",
    "counts": {"groups": 7, "groups_compared": 4, "comparison_sentences": 4},
    "comparisons": [{"kind": "comparison", "sentence": "X uses A whereas Y uses B",
                     "why": "both works are in the data and benchmarks group and both report the data, but with different values",
                     "evidence": {"works": ["r006", "r007"], "dimension": "data",
                                  "values": ["...", "..."], "empty_cell": null}}]
  },
  "rubric_evidence": [
    {"criterion": "完成度", "claim": "The draft has 4 of the 4 requested parts ...",
     "artifact": "draft.md", "locator": "## 4 Contributions", "value": "4/4"},
    {"criterion": "正确性", "claim": "The run's own checks give score ...",
     "artifact": "result.json", "locator": "checks.summary.score", "value": 0.946}
  ],
  "contract_completeness": {"introduction": {"status": "filled",
                                             "where": "result.json#introduction",
                                             "size": "1793 chars"}},
  "contract_uncertainty": [],
  "self_report_markdown": "# Self-report - example-001\n...",
  "checks": {"summary": {"score": 0.946, "passed": true, "rubric_ready": true}}
}
```

The numbers above are illustrative.  The shape is the contract: every gap names its evidence
and its `why`, every contribution names its pointer or says it has none, and every grader-facing
number names the artifact and locator that prove it.
