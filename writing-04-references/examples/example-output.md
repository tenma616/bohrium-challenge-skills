# Example output (illustrative, not a scored case)

Given `examples/example-manuscript.md` plus a library export, `cli.py all` writes:

- `revised.md` — same prose, markers renumbered by first mention:
  `... drift with temperature [1]. Compensation reduces the drift to 1.2 m [2].`
- `reference_list.txt` — the rebuilt list, one entry per line:
  `[1] Wang J. Thermal effects in receivers[J]. 2019. https://doi.org/...`
- `result.json` — `references`, `verification.verdicts` (one per sentence), `qa.summary`.
- Three figures — `citation_map.svg`, `dedupe.svg`, `numbering.svg`.

The numbers above are a shape, not a result: run the command on your own case for the real ones.
