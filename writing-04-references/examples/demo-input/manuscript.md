# Thermal Drift Compensation in Low-Cost GNSS Receivers: A Two-Stage Approach

## Abstract

Mass-market GNSS receivers are attractive because of their cost, but their thermal behaviour is poorly
characterised [1]. We evaluate twelve receivers across three sites and propose a two-stage compensation
model [2]. The drift fell from 4.7 m to 1.2 m after compensation, a 74% reduction [2].

## 1 Introduction

Low-cost GNSS hardware has been reviewed extensively over the past decade [3]. Previous work measured
drift in laboratory chambers and reported errors of 0.08-0.21 m per degree [4]. A recent study argued
that carrier-phase smoothing alone is sufficient [5]. However, that conclusion was based on a single
receiver model [6]. Market data suggest that such receivers dominate the consumer segment [8].

## 2 Methods

We collected 18 months of observations with a 31-degree chamber sweep. The compensation model uses only
the receiver's own temperature sensor and a 24-hour warm-up period. We compare against a dual-frequency
baseline that costs roughly ten times more. Positioning errors were evaluated with the 95th percentile
of horizontal error as the primary metric.

## 3 Results

The compensation reduced the 95th percentile horizontal error from 4.7 m to 1.2 m across all sites.
Figure 1 shows the error distribution before and after compensation. The residual error scales with the
temperature gradient rather than with the absolute temperature. Table 2 summarises the per-site
statistics.

## 4 Discussion

Our results contradict the claim that smoothing alone is sufficient [5]. The improvement is largest at
cold start, where the receiver has no thermal history. A field study reported similar gains using a
different estimator [7]. The approach requires no additional hardware and no external correction
service.

## 参考文献

[1] WANG L, CHEN H. Thermal effects in mass-market GNSS receivers[J]. Journal of Navigation, 2019, 72(3): 445-462.
[2] Smith J, Lee K. Two-stage drift compensation for low-cost receivers[J]. GPS Solutions, 2021, 25(2): 51-66.
[3] ZHANG Y. Low-cost GNSS: a review[J]. Survey Review, 2018, 50(361): 233-241.
[4] Brown T, Green M, White S, Black R. Chamber measurements of thermal drift[J]. Measurement, 2020, 151: 107-119.
[5] Ito K. Carrier-phase smoothing alone is sufficient for low-cost receivers[J]. Navigation, 2022, 69(1): 12-25.
[6] Ito K, Sato M. Single-model validation of smoothing-based compensation[J]. Navigation, 2023, 70(2): 88-97.
[7] Kumar R. Field validation of thermal compensation[J]. IEEE Transactions on Instrumentation and Measurement, 2021, 70: 1-9.
[8] European GNSS Agency. GNSS market report[R]. Prague: GSA, 2019.
