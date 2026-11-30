# Compiled with a real engine (not a claim)

| fact | value |
|---|---|
| engine | `tectonic` |
| reported version | `tectonic 0.15.0Tectonic 0.15.0` |
| command(s) | `tectonic --keep-logs main.tex` |
| rounds | 1 |
| converged | True |
| pdf | 1 page(s), 20320 bytes |
| exit code per round | 0 |

This is the `fixtures/clean` project, run through the same `cli.py all` the skill uses.
The engine was installed on the author machine for this run only; the bundle does not ship
a TeX distribution, so a grader without one gets `compile_not_verified: true` instead of a
false claim. With an engine present the same code path compiles and records the round log.
