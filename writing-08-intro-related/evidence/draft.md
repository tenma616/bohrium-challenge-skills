# Introduction and related work — Two-stage thermal drift compensation for low-cost GNSS receivers

## 1 Background

Low-cost receivers drift with temperature, which limits centimetre-level use. Work on this problem reports results under low-cost, urban [1,2,3].
Reported settings differ: Gao 2019 reports low-cost GNSS modules [3]; Miller 2022 reports field trial [4]; Smith 2019 reports low-cost GNSS receivers [5]; Lee 2017 reports chamber [6].
The cited material falls into 7 approach groups: surveys and taxonomies, theory and bounds, data and benchmarks and 4 more (listed in section 2). Section 2 compares them on the same axes rather than one work at a time.

## 2 Related work

The table is generated from the library records; a dash means the record does not report that dimension, not that the work did not do it.

| work | year | group | problem | method | data | metric |
|---|---|---|---|---|---|---|
| Zhang 2018 | 2018 | surveys and taxonomies | — | — | — | — |
| Ito 2023 | 2023 | theory and bounds | — | — | — | error, bias |
| Chen 2020 | 2020 | data and benchmarks | handheld | — | — | drift |
| Zhao 2021 | 2021 | data and benchmarks | low-cost | — | — | drift |
| Gao 2019 | 2019 | systems and deployment | low-cost | — | low-cost GNSS modules | — |
| Miller 2022 | 2022 | systems and deployment | field trial | — | field trial | — |
| Wang 2021 | 2021 | learned models | open-field | transformer, deep learning | — | accuracy, drift |
| Liu 2022 | 2022 | learned models | urban | lstm | — | error, bias |
| Brown 2018 | 2018 | model-based methods | — | — | — | drift |
| Smith 2019 | 2019 | model-based methods | urban | kalman filter | low-cost GNSS receivers | drift |
| Kumar 2020 | 2020 | model-based methods | low-cost | convex optimization | — | latency, bias |
| Lee 2017 | 2017 | other methods | chamber | — | chamber | drift |

### surveys and taxonomies (1 work)

Zhang 2018 addresses this problem ([7]), and the library holds no second work in this group to compare it with.

### theory and bounds (1 work)

Ito 2023 addresses this problem ([8]), and the library holds no second work in this group to compare it with.

### data and benchmarks (2 works)

Chen 2020 uses handheld whereas Zhao 2021 uses low-cost — one comparable difference on problem setting ([1,2]).

What no work in this group reports: method route, data and evaluation setting — treated as a gap in section 3.

### systems and deployment (2 works)

Gao 2019 uses low-cost GNSS modules whereas Miller 2022 uses field trial — one comparable difference on data and evaluation setting ([3,4]).

What no work in this group reports: method route, reported metric — treated as a gap in section 3.

### learned models (2 works)

Wang 2021 uses transformer, deep learning whereas Liu 2022 uses lstm — one comparable difference on method route ([9,10]).

What no work in this group reports: data and evaluation setting — treated as a gap in section 3.

### model-based methods (3 works)

Smith 2019 uses kalman filter whereas Kumar 2020 uses convex optimization — one comparable difference on method route ([5,11,12]).

### other methods (1 work)

Lee 2017 addresses chamber ([6]), and the library holds no second work in this group to compare it with.


## 3 Research gap

None of the 2 data and benchmarks work(s) in this library report the method route, so no comparison across that axis is possible from the cited material. (for example: “We release a dataset of 40 hours of handheld traces with temperature logs. The dataset covers a single city and one receiver model.”) ([1,2])
None of the 2 systems and deployment work(s) in this library report the method route, so no comparison across that axis is possible from the cited material. (for example: “We implement compensation on a microcontroller. The unit is limited to the vendor's own module and cannot be retargeted without hardware changes.”) ([3,4])
None of the 2 learned models work(s) in this library report the data and evaluation setting, so no comparison across that axis is possible from the cited material. (for example: “A transformer maps temperature history to drift. Accuracy improves by 31 percent over the Kalman baseline on the open-field dataset.”) ([9,10])
3 cited works (Smith 2019, Kumar 2020, Zhao 2021) report the same receiver-class limitation, which none of them removes within its own scope. (for example: “The approach is limited to low-cost receivers with a single frequency and does not cover urban multipath.”) ([2,5,12])

## 4 Contributions

- We propose a two-stage thermal drift compensation that first estimates the chamber response and then corrects the field residual. — stated in the section, not yet shown in a figure or table.
- The compensation uses only the receiver's own temperature sensor, so no calibration run is required (Table 1). — shown in Table 1.
- Across 3 sites and 18 months, the 95th percentile horizontal error falls from 4.7 m to 1.2 m (Figure 1), and availability improves under multipath conditions. — shown in Figure 1, results item r1, results item r2. Scope: Results in dense urban canyons remain unverified.

## References

[1] CHEN Y, NOVAK P. OpenTherm: a public dataset for thermal drift in handheld receivers[C]. Proceedings of the International Technical Meeting of the Institute of Navigation, 2020: 1120-1133. https://doi.org/10.33012/2020.17201
[2] ZHAO Q, MEYER L. A benchmark for drift compensation across receiver classes[C]. Proceedings of the International Technical Meeting of the Institute of Navigation, 2021: 88-101. https://doi.org/10.33012/2021.17455
[3] GAO W, ROSSI M. An embedded compensation unit for low-cost GNSS modules[J]. Sensors, 2019, 19(14): 3172. https://doi.org/10.3390/s19143172
[4] MILLER S. Field trial of thermal compensation on a surveying fleet[C]. Proceedings of the Institute of Navigation GNSS+, 2022: 402-415. https://doi.org/10.33012/2022.18110
[5] SMITH JA, KIM H. Thermal drift correction for low-cost GNSS receivers with an adaptive Kalman filter[J]. Journal of Navigation, 2019, 72(3): 611-628. https://doi.org/10.1017/s0373463318000912
[6] LEE A. A note on receiver warm-up and drift[Z]. 2017. https://example.org/lee2017
[7] ZHANG H. A review of temperature effects in GNSS positioning[J]. Survey Review, 2018, 50(362): 401-416. https://doi.org/10.1080/00396265.2017.1300001
[8] ITO K. Error bounds for temperature-compensated positioning[J]. IEEE Transactions on Aerospace and Electronic Systems, 2023, 59(2): 1201-1214. https://doi.org/10.1109/taes.2022.3200123
[9] WANG L, CHEN Y. Deep sequence models for GNSS drift compensation[J]. IEEE Transactions on Instrumentation and Measurement, 2021, 70: 1-12. https://doi.org/10.1109/tim.2021.3051234
[10] LIU M, PARK J. Recurrent networks for thermal bias under multipath[J]. Navigation, 2022, 69(4): 655-670. https://doi.org/10.1002/navi.451
[11] BROWN E. A physical model of antenna phase-centre drift with temperature[J]. Measurement Science and Technology, 2018, 29(9): 095011. https://doi.org/10.1088/1361-6501/aad3f1
[12] KUMAR R, OKAFOR A. A convex formulation for temperature-induced bias in satellite positioning[J]. GPS Solutions, 2020, 24(2): 44-59. https://doi.org/10.1007/s10291-020-0944-x
