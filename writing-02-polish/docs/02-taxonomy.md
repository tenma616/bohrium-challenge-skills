# Edit taxonomy: what counts as a fix

Each edit must name a defect from this list. If the defect is not here, the edit
is out of contract — flag it instead of applying it.

| Type | Defect it removes | Example (original → revised) | Not this |
|---|---|---|---|
| `grammar` | agreement, tense, article, preposition, number, dangling modifier | `The results suggests` → `The results suggest` | changing a correct tense for variety |
| `punctuation` | wrong comma/semicolon/dash, missing space, mismatched quotes | `however we` → `however, we` | switching every comma to a dash |
| `collocation` | a word combination no native academic writer uses | `make a research` → `conduct a study` | replacing a rare-but-correct phrase |
| `term` | one concept, several surface forms; undefined abbreviation | `cell death … apoptosis … PCD` → one form, defined once | swapping a valid synonym for your favourite |
| `register` | spoken, promotional, or over-absolute wording in academic prose | `huge improvement` → `substantial improvement` | making cautious text sound confident |
| `clarity` | genuine ambiguity: unclear referent, garden-path, ambiguous scope | `this may be due to A and B` (which one?) → explicit subject | shortening a clear sentence because it is long |
| `consistency` | spelling variety, hyphenation, unit style, heading capitalisation used inconsistently | `well-known` / `well known` → one form | imposing a new style guide the brief did not ask for |
| `grammar+term` | both in one sentence, both named in the reason | — | bundling unrelated edits |

## Acceptance test for any edit

An edit is admissible only if all five hold:

1. **Named defect** — the reason states the defect, not the improvement.
2. **Smallest span** — the rest of the sentence is unchanged.
3. **Protected tokens intact** — no number, unit, citation, cross-reference or
   hedge moved.
4. **Meaning preserved** — a careful reader of the original would accept the
   revised sentence as the same claim.
5. **Reversible** — original + revised in the ledger is enough to undo it.

## Counter-examples (reject these edits)

- Splitting one long but grammatical sentence into three "for readability".
- Replacing `may` with `can`, or `suggests` with `shows`.
- Adding `significantly` where the statistics did not test significance.
- Adding a transition (`Moreover,`) that implies a relation the author did not state.
- Deleting a repetition that carried emphasis the author intended.
- Translating a term into a "more standard" one without a source in the term table.
- Reordering `A and B` to `B and A`.
- Rewriting a passive sentence into active voice when the actor is unknown.

## When in doubt

Leave it unchanged and log a `needs_human` row in `report.md`:

```
- location: Results ¶2 S3
  question: "is 'markedly' the author's intended strength, or should it be 'moderately'?"
  why: changing it would alter the claim; no data to decide.
```

Unchanged text is not a failure. An unjustified change is.
