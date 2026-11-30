# Limitations

1. **No engine on the build machine means no PDF.** The tool records the commands and says so; the
   evaluation image is expected to have TeX Live or MiKTeX.
2. The scanner is lexical: macros defined with `\def` that change catcodes, `\verb` containing
   braces, and `\makeatletter` trickery can confuse the brace balance.
3. `\input` is only resolved when the file exists at the recorded path; computed paths are reported
   as `include_missing`.
4. Duplicate reference merging is *proposed* (same DOI, same title), never applied: dropping a
   bibliography entry changes the paper.
5. Table checks count `&` against the column spec; nested tables and `\multicolumn` are reported but
   not fully modelled.
6. `Overfull \hbox` warnings are only visible when an engine runs; without one, column widths are not
   checked.
7. Encoding problems are detected via U+FFFD, not by guessing the original bytes.
8. The fixer's `close_env` and `close_brace` insert at the end of the body; a human should confirm the
   argument boundary when the missing brace is inside a long paragraph.
9. Templates are checked structurally (class file present, title/author/abstract/maketitle, keywords)
   — not against a specific venue's style guide.
10. Nothing here judges whether the mathematics is right.
11. The static audit behind `rubric_evidence[0]` proves brace/environment/package/reference closure, not
    that a compiler will build the project: a warning-only failure or a package version skew is invisible
    without an engine. That is exactly why the claim is `compile_not_verified`, not "compiles".
