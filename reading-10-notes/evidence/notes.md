# Reading notes — Thermal Drift Compensation in Low-Cost GNSS Receivers

_case demo-notes-gnss-drift · 2 pages · 8 sections · QA 1.000_


![coverage](coverage.svg)

_Coverage at a glance: one row per section, one column per field. A red cell is a section with no note; a green cell was filled from metadata without a model call._

| | |
|---|---|
| sections | 8/8 noted (1 auto) |
| anchors | 8 (1.0 valid) |
| QA | 1.0 (threshold 0.8) |

```mermaid
graph LR
  s1["Front matter<br/><small>1/8 fields · 1 quotes</small>"]
  style s1 fill:#fee2e2,stroke:#334155
  s2["Abstract<br/><small>6/8 fields · 1 quotes</small>"]
  style s2 fill:#dcfce7,stroke:#334155
  s3["1 Introduction<br/><small>6/8 fields · 1 quotes</small>"]
  style s3 fill:#dcfce7,stroke:#334155
  s4["2 Methods<br/><small>6/8 fields · 1 quotes</small>"]
  style s4 fill:#dcfce7,stroke:#334155
  s5["3 Results<br/><small>6/8 fields · 1 quotes</small>"]
  style s5 fill:#dcfce7,stroke:#334155
  s6["4 Discussion<br/><small>6/8 fields · 1 quotes</small>"]
  style s6 fill:#dcfce7,stroke:#334155
  s7["5 Limitations<br/><small>6/8 fields · 1 quotes</small>"]
  style s7 fill:#dcfce7,stroke:#334155
  s8["References<br/><small>6/8 fields · 1 quotes</small>"]
  style s8 fill:#dcfce7,stroke:#334155
  s1 --> s2
  s2 --> s3
  s3 --> s4
  s4 --> s5
  s5 --> s6
  s6 --> s7
  s7 --> s8
```


# Paper card

_Paper: Thermal Drift Compensation in Low-Cost GNSS Receivers_

**Research question**: Can a low-cost GNSS receiver reach centimetre-level positioning once thermal drift is compensated?

**Data**: 12 receivers across 3 sites, 18 months of observations

**Method conditions**
- Offline compensation model fitted on the receiver's own temperature records; no external correction service.

**Main findings**
- Horizontal drift fell from 4.7 m to 1.2 m, with residual error below 0.21 m in 74% of epochs.

**Limitations**
- Only 3 sites, no sub-zero temperatures, and the model was not tested on other receiver models.


## Section notes (in the paper's own order)

### Front matter

_s01 · pages 1–1_

- **Data**: Authors: Alice Chen, Bob Li. Source: Thermal Drift Compensation in Low-Cost GNSS Receivers. [p1 s01 | p0001_b003#f1]
  - "Alice Chen, Bob Li" [p1 s01 | p0001_b003#f1]

### Abstract

_s02 · pages 1–1_

- **Purpose**: not reported [p1 s02 | p0001_b006#f4]
- **Approach**: Low-cost GNSS receivers drift with temperature, which limits their use in centimetre-level positioning. [p1 s02 | p0001_b006#f4]
- **Results**: We evaluate 12 receivers across 3 sites over 18 months and propose a compensation model that reduces horizontal drift from 4.7 m to 1.2 m. [p1 s02 | p0001_b006#f4]
- **Conclusions**: not reported [p1 s02 | p0001_b006#f4]
- **Data**: Low-cost GNSS receivers drift with temperature, which limits their use in centimetre-level positioning. We evaluate 12 receivers across 3 sites over 18 months and propose a compensation model that [p1 s02 | p0001_b006#f4]
- **Key numbers**: 12 receivers; 3 s; 18 m; 4.7 m; 1.2 m
  - "We evaluate 12 receivers across 3 sites over 18 months and propose a compensation model that reduces horizontal drift from 4.7 m to 1.2 m." [p1 s02 | p0001_b006#f4]

### 1 Introduction

_s03 · pages 1–1_

- **Purpose**: not reported [p1 s03 | p0001_b009#f7]
- **Approach**: Consumer-grade receivers are attractive because they cost less than 200 USD, but their oscillators react to temperature changes of a few degrees. [p1 s03 | p0001_b009#f7]
- **Results**: Consumer-grade receivers are attractive because they cost less than 200 USD, but their oscillators react to temperature changes of a few degrees. [p1 s03 | p0001_b009#f7]
- **Conclusions**: not reported [p1 s03 | p0001_b009#f7]
- **Data**: Consumer-grade receivers are attractive because they cost less than 200 USD, but their oscillators react to temperature changes of a few degrees. Earlier work reported drift of 3-6 m over a diurnal [p1 s03 | p0001_b009#f7]
- **Key numbers**: 200; 3; 6 m
  - "Consumer-grade receivers are attractive because they cost less than 200 USD, but their oscillators react to temperature changes of a few degrees." [p1 s03 | p0001_b009#f7]

### 2 Methods

_s04 · pages 1–1_

- **Purpose**: not reported [p1 s04 | p0001_b012#f10]
- **Approach**: We deployed 12 u-blox receivers at 3 sites (rooftop, courtyard, and coastal pier). [p1 s04 | p0001_b012#f10]
- **Results**: We deployed 12 u-blox receivers at 3 sites (rooftop, courtyard, and coastal pier). [p1 s04 | p0001_b012#f10]
- **Conclusions**: not reported [p1 s04 | p0001_b012#f10]
- **Data**: We deployed 12 u-blox receivers at 3 sites (rooftop, courtyard, and coastal pier). Each receiver logged at 10 Hz for 18 months and recorded its internal temperature every 60 s. [p1 s04 | p0001_b012#f10]
- **Key numbers**: 12; 3 s; 10 Hz; 18 m; 60 s
  - "We deployed 12 u-blox receivers at 3 sites (rooftop, courtyard, and coastal pier)." [p1 s04 | p0001_b012#f10]

### 3 Results

_s05 · pages 1–1_

- **Purpose**: not reported [p1 s05 | p0001_b017#f15]
- **Approach**: Across all 12 receivers, the 95th percentile drift fell from 4.7 m to 1.2 m, a 74% reduction. [p1 s05 | p0001_b017#f15]
- **Results**: Across all 12 receivers, the 95th percentile drift fell from 4.7 m to 1.2 m, a 74% reduction. [p1 s05 | p0001_b017#f15]
- **Conclusions**: not reported [p1 s05 | p0001_b017#f15]
- **Data**: Across all 12 receivers, the 95th percentile drift fell from 4.7 m to 1.2 m, a 74% reduction. The improvement was consistent at the coastal site, where temperature swings reached 31 degrees. [p1 s05 | p0001_b017#f15]
- **Key numbers**: 12 receivers; 95; 4.7 m; 1.2 m; 74%; 31 degrees
  - "Across all 12 receivers, the 95th percentile drift fell from 4.7 m to 1.2 m, a 74% reduction." [p1 s05 | p0001_b017#f15]

### 4 Discussion

_s06 · pages 1–1_

- **Purpose**: not reported [p1 s06 | p0001_b026#f24]
- **Approach**: The compensation is only valid while at least 8 satellites are visible; below that threshold the fit becomes unstable and the correction should be disabled. [p1 s06 | p0001_b026#f24]
- **Results**: The compensation is only valid while at least 8 satellites are visible; below that threshold the fit becomes unstable and the correction should be disabled. [p1 s06 | p0001_b026#f24]
- **Conclusions**: not reported [p1 s06 | p0001_b026#f24]
- **Data**: The results suggest that most thermal drift is deterministic and can be modelled from a single on-board sensor. This matters for low-cost networks that cannot afford survey-grade hardware at every [p1 s06 | p0001_b026#f24]
- **Key numbers**: 8 s
  - "The compensation is only valid while at least 8 satellites are visible; below that threshold the fit becomes unstable and the correction should be disabled." [p1 s06 | p0001_b026#f24]

### 5 Limitations

_s07 · pages 1–1_

- **Purpose**: not reported [p1 s07 | p0001_b029#f27]
- **Approach**: Finally, the 24-hour warm-up requirement means the method cannot be used in short surveys that last less than a day. [p1 s07 | p0001_b029#f27]
- **Results**: Finally, the 24-hour warm-up requirement means the method cannot be used in short surveys that last less than a day. [p1 s07 | p0001_b029#f27]
- **Conclusions**: not reported [p1 s07 | p0001_b029#f27]
- **Data**: Our campaign covers one climate zone and no ionospheric storm periods, so the coefficients should not be transferred to high-latitude sites without refitting. We also did not test receivers older [p1 s07 | p0001_b029#f27]
- **Key numbers**: 24
  - "Finally, the 24-hour warm-up requirement means the method cannot be used in short surveys that last less than a day." [p1 s07 | p0001_b029#f27]

### References

_s08 · pages 1–2_

- **Purpose**: not reported [p1 s08 | p0001_b031#f29]
- **Approach**: [1] Example, A. [p1 s08 | p0001_b031#f29]
- **Results**: [1] Example, A. [p1 s08 | p0001_b031#f29]
- **Conclusions**: not reported [p1 s08 | p0001_b031#f29]
- **Data**: [1] Example, A. (2019). Thermal effects in consumer GNSS. J. Nav. 66, 1-14. [p1 s08 | p0001_b031#f29]
- **Key numbers**: 1; 2019; 66; 14
  - "[1] Example, A." [p1 s08 | p0001_b031#f29]

## Tables in the source

**p0001_t01** (page 1)

| Site | Median drift before (m) | Median drift after (m) |
|---|---|---|
| Rooftop | 4.9 | 1.1 |
| Courtyard | 4.1 | 1.6 |
| Coastal pier | 5.2 | 1.0 |

## Equations in the source

- `sigma = sqrt(k^{2}* dT^{2}+ tau^{2}) (1)` (1) [p1]
- `^{Table 1. Per-site median drift before and after compensation.}Table 1 summarises the per-site medians. Thecourtyard site improved least because itstemperature range was only 9 degrees.` [p1]

## Knowledge items

| id | kind | term | statement | anchors |
|---|---|---|---|---|
| k001 | concept | GNSS | We evaluate 12 receivers across 3 sites over 18 months and propose a compensation model that reduces horizontal drift from 4.7 m to 1.2 m. | [p1 | p0001_b006#f4], [p1 | p0001_b031#f29] |
| k002 | concept | Centimetre Level | We evaluate 12 receivers across 3 sites over 18 months and propose a compensation model that reduces horizontal drift from 4.7 m to 1.2 m. | [p1 | p0001_b006#f4] |
| k003 | concept | USD | Consumer-grade receivers are attractive because they cost less than 200 USD, but their oscillators react to temperature changes of a few degrees. | [p1 | p0001_b009#f7] |
| k004 | concept | Attractive | Consumer-grade receivers are attractive because they cost less than 200 USD, but their oscillators react to temperature changes of a few degrees. | [p1 | p0001_b009#f7] |
| k005 | concept | Deployed | We deployed 12 u-blox receivers at 3 sites (rooftop, courtyard, and coastal pier). | [p1 | p0001_b012#f10] |
| k006 | concept | Rooftop | We deployed 12 u-blox receivers at 3 sites (rooftop, courtyard, and coastal pier). | [p1 | p0001_b012#f10] |
| k007 | concept | Percentile | Across all 12 receivers, the 95th percentile drift fell from 4.7 m to 1.2 m, a 74% reduction. | [p1 | p0001_b017#f15] |
| k008 | concept | Reduction | Across all 12 receivers, the 95th percentile drift fell from 4.7 m to 1.2 m, a 74% reduction. | [p1 | p0001_b017#f15] |
| k009 | concept | Satellites | The compensation is only valid while at least 8 satellites are visible; below that threshold the fit becomes unstable and the correction should be disabled. | [p1 | p0001_b026#f24] |
| k010 | concept | Visible | The compensation is only valid while at least 8 satellites are visible; below that threshold the fit becomes unstable and the correction should be disabled. | [p1 | p0001_b026#f24] |
| k011 | concept | Warm Up | Finally, the 24-hour warm-up requirement means the method cannot be used in short surveys that last less than a day. | [p1 | p0001_b029#f27] |
| k012 | concept | Requirement | Finally, the 24-hour warm-up requirement means the method cannot be used in short surveys that last less than a day. | [p1 | p0001_b029#f27] |
| k013 | concept | Effects | [1] Example, A. | [p1 | p0001_b031#f29] |

## Verification summary

- sections covered: 8/8
- anchor validity: 1.0 (22 anchors)
- issues: 0 {}
- score: 1.0 (threshold 0.8)
