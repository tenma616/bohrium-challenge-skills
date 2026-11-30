# Evidence index

Every claim in the draft points back to a record, a figure, a table or a results item.

## Gaps and their derivation

| gap | kind | derived from | evidence | answered by |
|---|---|---|---|---|
| g01 | unreported_axis | coverage[method][data] == 0 | Chen 2020 (r006); Zhao 2021 (r007) | c02 |
| g02 | unreported_axis | coverage[method][system] == 0 | Gao 2019 (r008); Miller 2022 (r009) | c02 |
| g03 | unreported_axis | coverage[data][learning] == 0 | Wang 2021 (r004); Liu 2022 (r005) | c03 |
| g04 | recurring_limitation | limitation topic 'receiver-class' appears in 3 independent records | Smith 2019 (r001); Kumar 2020 (r002); Zhao 2021 (r007) | — |

## Contributions and their evidence

| contribution | status | points at | numbers | scope |
|---|---|---|---|---|
| c01 | section_only | section:s03 | — | — |
| c02 | mapped | table:tab1; section:s03 | 1 | — |
| c03 | mapped | figure:fig1; section:s04; results:r1; results:r2 | 3, 18, 4.7 m, 1.2 m, 1 | Results in dense urban canyons remain unverified. |

## Library records

| rid | year | title | group | cited |
|---|---|---|---|---|
| r001 | 2019 | Thermal drift correction for low-cost GNSS receivers with an adaptive Kalman filter | model | yes |
| r002 | 2020 | A convex formulation for temperature-induced bias in satellite positioning | model | yes |
| r003 | 2018 | A physical model of antenna phase-centre drift with temperature | model | yes |
| r004 | 2021 | Deep sequence models for GNSS drift compensation | learning | yes |
| r005 | 2022 | Recurrent networks for thermal bias under multipath | learning | yes |
| r006 | 2020 | OpenTherm: a public dataset for thermal drift in handheld receivers | data | yes |
| r007 | 2021 | A benchmark for drift compensation across receiver classes | data | yes |
| r008 | 2019 | An embedded compensation unit for low-cost GNSS modules | system | yes |
| r009 | 2022 | Field trial of thermal compensation on a surveying fleet | system | yes |
| r010 | 2018 | A review of temperature effects in GNSS positioning | review | yes |
| r011 | 2023 | Error bounds for temperature-compensated positioning | theory | yes |
| r012 | 2017 | A note on receiver warm-up and drift | other | yes |

## How to falsify this draft

1. Pick a gap in section 3 and check the quoted sentence in the cited record.
2. Pick a contribution and open the figure or table it points at.
3. Search the draft for a number and confirm it appears in the material.
4. Look for `[n]` markers on every sentence about other work.
5. Run `python -m pytest tests -q` and `python tools/benchmark.py`.
