# What this does not do

1. **No semantic judgement of a claim's truth.** Support is a term-overlap estimate; a sentence can
   be well cited and still wrong.
2. **No library lookup.** DOI resolution is optional (`--online`) and only says whether a handle
   exists, not whether the metadata matches the paper.
3. **No PDF/Word layout work.** DOCX is read from `word/document.xml`; footnotes and comments are
   only partially reconstructed, and tracked changes are ignored.
4. **Merging is rule-based, not learned.** Chinese/English title pairs without shared authors are
   refused rather than guessed — false negatives are preferred to wrong merges.
5. **Citations are inserted, prose is not rewritten.** A sentence that needs a new claim-level
   rewrite stays as it was; the tool only adds markers and rebuilds the list.
6. **Placement is clause-level, not phrase-level.** A long sentence with two claims gets one marker
   at the first clause that needs support; splitting it is the author's job.
7. **Numeric styles only for new markers.** Author–date manuscripts are respected (markers rewritten
   in place) but the tool does not convert a numeric manuscript to author–date.
8. **Uncited works are reported, not silently listed.** If a reviewer expects them in the list, add
   them by hand — the tool will not invent a citation for them.
9. **Offline by default.** Without `--online` every DOI is reported as `doi_not_checked`.
10. **Fixture-tested.** The rules are tuned on a synthetic two-paper library; a real GB/T export may
    carry field variants that need one more mapping line.
