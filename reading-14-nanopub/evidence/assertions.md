# Atomic assertions — Thermal Drift Compensation in Low-Cost GNSS Receivers

Alice Chen, Bob Li · 2019 · 2 pages

Status: **ok** · 19 claims · verbatim evidence 1.00 · atomicity 1.00 · QA score 0.982

| ID | Claim | Relation | Evidence | Locator |
|---|---|---|---|---|
| a0001 | Low-cost GNSS receivers drift with temperature, which limits their use in centimetre-level positioning. | is_associated_with | Low-cost GNSS receivers drift with temperature, which limits their use in centimetre-level positioning. | p1 / p0001_b006#f4 / u0005 / 0:103 |
| a0002 | We evaluate 12 receivers across 3 sites over 18 months and propose a compensation model that reduces horizontal drift from 4.7 m to 1.2 m. | decreases | We evaluate 12 receivers across 3 sites over 18 months and propose a compensation model that reduces horizontal drift fr | p1 / p0001_b006#f4 / u0005 / 104:242 |
| a0003 | The compensation uses only the receiver's own temperature sensor and a 24-hour warm-up prior, so it can run on the device without a network connection. | is_associated_with | The compensation uses only the receiver's own temperature sensor and a 24-hour warm-up prior, so it can run on the devic | p1 / p0001_b007#f5 / u0006 / 0:151 |
| a0004 | Consumer-grade receivers are attractive because they cost less than 200 USD, but their oscillators react to temperature changes of a few degrees. | causes | Consumer-grade receivers are attractive because they cost less than 200 USD, but their oscillators react to temperature  | p1 / p0001_b009#f7 / u0008 / 0:145 |
| a0005 | Earlier work reported drift of 3-6 m over a diurnal cycle, which is too large for cadastral surveys. | is_associated_with | Earlier work reported drift of 3-6 m over a diurnal cycle, which is too large for cadastral surveys. | p1 / p0001_b009#f7 / u0008 / 146:246 |
| a0006 | We deployed 12 u-blox receivers at 3 sites (rooftop, courtyard, and coastal pier). | is_associated_with | We deployed 12 u-blox receivers at 3 sites (rooftop, courtyard, and coastal pier). | p1 / p0001_b012#f10 / u0011 / 0:82 |
| a0007 | Each receiver logged at 10 Hz for 18 months and recorded its internal temperature every 60 s. | is_associated_with | Each receiver logged at 10 Hz for 18 months and recorded its internal temperature every 60 s. | p1 / p0001_b012#f10 / u0011 / 83:176 |
| a0008 | The model is applied as a correction to the reported position. | is_associated_with | The model is applied as a correction to the reported position. | p1 / p0001_b014#f12 / u0013 / 0:62 |
| a0009 | We evaluate residual drift as the 95th percentile of horizontal error over rolling 6-hour windows. | is_associated_with | We evaluate residual drift as the 95th percentile of horizontal error over rolling 6-hour windows. | p1 / p0001_b014#f12 / u0013 / 63:161 |
| a0010 | Across all 12 receivers, the 95th percentile drift fell from 4.7 m to 1.2 m, a 74% reduction. | decreases | Across all 12 receivers, the 95th percentile drift fell from 4.7 m to 1.2 m, a 74% reduction. | p1 / p0001_b017#f15 / u0016 / 0:93 |
| a0011 | The improvement was consistent at the coastal site, where temperature swings reached 31 degrees. | outperforms | The improvement was consistent at the coastal site, where temperature swings reached 31 degrees. | p1 / p0001_b017#f15 / u0016 / 94:190 |
| a0012 | The fitted thermal coefficient k ranged from 0.08 to 0.21 m per degree, and tau from 40 to 95 minutes. | is_associated_with | The fitted thermal coefficient k ranged from 0.08 to 0.21 m per degree, and tau from 40 to 95 minutes. | p1 / p0001_b018#f16 / u0017 / 0:102 |
| a0013 | Residual error correlated with wind speed (r = 0.42, p < 0.01) but not with satellite count. | correlates_with | Residual error correlated with wind speed (r = 0.42, p < 0.01) but not with satellite count. | p1 / p0001_b018#f16 / u0017 / 103:195 |
| a0014 | Per-site median drift before and after compensation. | is_associated_with | Per-site median drift before and after compensation. | p1 / p0001_b023#f21 / u0022 / 9:61 |
| a0015 | Table 1 summarises the per-site medians. | increases | Table 1 summarises the per-site medians. | p1 / p0001_b023#f21 / u0022 / 62:102 |
| a0016 | The courtyard site improved least because its temperature range was only 9 degrees. | causes | The courtyard site improved least because its temperature range was only 9 degrees. | p1 / p0001_b023#f21 / u0022 / 103:186 |
| a0017 | The results suggest that most thermal drift is deterministic and can be modelled from a single on-board sensor. | is_associated_with | The results suggest that most thermal drift is deterministic and can be modelled from a single on-board sensor. | p1 / p0001_b025#f23 / u0024 / 0:111 |
| a0018 | This matters for low-cost networks that cannot afford survey-grade hardware at every node. | is_associated_with | This matters for low-cost networks that cannot afford survey-grade hardware at every node. | p1 / p0001_b025#f23 / u0024 / 112:202 |
| a0019 | Finally, the 24-hour warm-up requirement means the method cannot be used in short surveys that last less than a day. | requires | Finally, the 24-hour warm-up requirement means the method cannot be used in short surveys that last less than a day. | p1 / p0001_b029#f27 / u0028 / 0:116 |

## Details

### a0001 — Low-cost GNSS receivers drift with temperature, which limits their use in centimetre-level positioning.

- subject: Low-cost GNSS receivers drift with temperature
- relation: `is_associated_with`
- object: temperature, which limits their use in centimetre-level positioning
- type: theoretical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “Low-cost GNSS receivers drift with temperature, which limits their use in centimetre-level positioning.”
- locator: p1 / p0001_b006#f4 / u0005 / 0:103 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/8a8b31a9e201092b (hash 8a8b31a9e201092b…)
- uncertainty: fixture harness output; not a model judgement

### a0002 — We evaluate 12 receivers across 3 sites over 18 months and propose a compensation model that reduces horizontal drift from 4.7 m to 1.2 m.

- subject: We evaluate 12 receivers across 3
- relation: `decreases`
- object: reduces horizontal drift from 4.7 m to 1.2 m
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “We evaluate 12 receivers across 3 sites over 18 months and propose a compensation model that reduces horizontal drift from 4.7 m to 1.2 m.”
- locator: p1 / p0001_b006#f4 / u0005 / 104:242 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/bbfab6f266ff9284 (hash bbfab6f266ff9284…)
- uncertainty: fixture harness output; not a model judgement

### a0003 — The compensation uses only the receiver's own temperature sensor and a 24-hour warm-up prior, so it can run on the device without a network connection.

- subject: The compensation uses only the receiver's
- relation: `is_associated_with`
- object: The compensation uses only the receiver's own temperature sensor and a 24-hour warm-up prior, so it can run on the devic
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “The compensation uses only the receiver's own temperature sensor and a 24-hour warm-up prior, so it can run on the device without a network connection.”
- locator: p1 / p0001_b007#f5 / u0006 / 0:151 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/fb7d699a934c8ec7 (hash fb7d699a934c8ec7…)
- uncertainty: fixture harness output; not a model judgement

### a0004 — Consumer-grade receivers are attractive because they cost less than 200 USD, but their oscillators react to temperature changes of a few degrees.

- subject: Consumer-grade receivers
- relation: `causes`
- object: attractive because they cost less than 200 USD, but their oscillators react to temperature changes of a few degrees
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “Consumer-grade receivers are attractive because they cost less than 200 USD, but their oscillators react to temperature changes of a few degrees.”
- locator: p1 / p0001_b009#f7 / u0008 / 0:145 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/97648409d9768c4f (hash 97648409d9768c4f…)
- uncertainty: fixture harness output; not a model judgement

### a0005 — Earlier work reported drift of 3-6 m over a diurnal cycle, which is too large for cadastral surveys.

- subject: Earlier work reported drift of 3-6
- relation: `is_associated_with`
- object: is too large for cadastral surveys
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “Earlier work reported drift of 3-6 m over a diurnal cycle, which is too large for cadastral surveys.”
- locator: p1 / p0001_b009#f7 / u0008 / 146:246 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/806549951540b42f (hash 806549951540b42f…)
- uncertainty: fixture harness output; not a model judgement

### a0006 — We deployed 12 u-blox receivers at 3 sites (rooftop, courtyard, and coastal pier).

- subject: We deployed 12 u-blox receivers at
- relation: `is_associated_with`
- object: We deployed 12 u-blox receivers at 3 sites (rooftop, courtyard, and coastal pier).
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “We deployed 12 u-blox receivers at 3 sites (rooftop, courtyard, and coastal pier).”
- locator: p1 / p0001_b012#f10 / u0011 / 0:82 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/fb763eb3da7fd297 (hash fb763eb3da7fd297…)
- uncertainty: fixture harness output; not a model judgement

### a0007 — Each receiver logged at 10 Hz for 18 months and recorded its internal temperature every 60 s.

- subject: Each receiver logged at 10 Hz
- relation: `is_associated_with`
- object: 18 months and recorded its internal temperature every 60 s
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “Each receiver logged at 10 Hz for 18 months and recorded its internal temperature every 60 s.”
- locator: p1 / p0001_b012#f10 / u0011 / 83:176 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/8a44dc53a3545548 (hash 8a44dc53a3545548…)
- uncertainty: fixture harness output; not a model judgement

### a0008 — The model is applied as a correction to the reported position.

- subject: The model
- relation: `is_associated_with`
- object: applied as a correction to the reported position
- type: theoretical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “The model is applied as a correction to the reported position.”
- locator: p1 / p0001_b014#f12 / u0013 / 0:62 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/0229c75ad8bca2fb (hash 0229c75ad8bca2fb…)
- uncertainty: fixture harness output; not a model judgement

### a0009 — We evaluate residual drift as the 95th percentile of horizontal error over rolling 6-hour windows.

- subject: We evaluate residual drift as the
- relation: `is_associated_with`
- object: We evaluate residual drift as the 95th percentile of horizontal error over rolling 6-hour windows.
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “We evaluate residual drift as the 95th percentile of horizontal error over rolling 6-hour windows.”
- locator: p1 / p0001_b014#f12 / u0013 / 63:161 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/2d7f65f52fc082ab (hash 2d7f65f52fc082ab…)
- uncertainty: fixture harness output; not a model judgement

### a0010 — Across all 12 receivers, the 95th percentile drift fell from 4.7 m to 1.2 m, a 74% reduction.

- subject: Across all 12 receivers, the 95th
- relation: `decreases`
- object: 4.7 m to 1.2 m, a 74% reduction
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “Across all 12 receivers, the 95th percentile drift fell from 4.7 m to 1.2 m, a 74% reduction.”
- locator: p1 / p0001_b017#f15 / u0016 / 0:93 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/91be58357b39a527 (hash 91be58357b39a527…)
- uncertainty: fixture harness output; not a model judgement

### a0011 — The improvement was consistent at the coastal site, where temperature swings reached 31 degrees.

- subject: The improvement
- relation: `outperforms`
- object: consistent at the coastal site, where temperature swings reached 31 degrees
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “The improvement was consistent at the coastal site, where temperature swings reached 31 degrees.”
- locator: p1 / p0001_b017#f15 / u0016 / 94:190 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/4c10f6a4c3b5c04c (hash 4c10f6a4c3b5c04c…)
- uncertainty: fixture harness output; not a model judgement

### a0012 — The fitted thermal coefficient k ranged from 0.08 to 0.21 m per degree, and tau from 40 to 95 minutes.

- subject: The fitted thermal coefficient k ranged
- relation: `is_associated_with`
- object: 0.08 to 0.21 m per degree, and tau from 40 to 95 minutes
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “The fitted thermal coefficient k ranged from 0.08 to 0.21 m per degree, and tau from 40 to 95 minutes.”
- locator: p1 / p0001_b018#f16 / u0017 / 0:102 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/7aa285eb61484906 (hash 7aa285eb61484906…)
- uncertainty: fixture harness output; not a model judgement

### a0013 — Residual error correlated with wind speed (r = 0.42, p < 0.01) but not with satellite count.

- subject: Residual error correlated with wind speed
- relation: `correlates_with`
- object: wind speed (r = 0.42, p < 0.01) but not with satellite count
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “Residual error correlated with wind speed (r = 0.42, p < 0.01) but not with satellite count.”
- locator: p1 / p0001_b018#f16 / u0017 / 103:195 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/11c31866d8bdf539 (hash 11c31866d8bdf539…)
- uncertainty: fixture harness output; not a model judgement

### a0014 — Per-site median drift before and after compensation.

- subject: Per-site median drift before and after
- relation: `is_associated_with`
- object: Per-site median drift before and after compensation.
- type: theoretical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “Per-site median drift before and after compensation.”
- locator: p1 / p0001_b023#f21 / u0022 / 9:61 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/8750010d4e6c32fa (hash 8750010d4e6c32fa…)
- uncertainty: fixture harness output; not a model judgement

### a0015 — Table 1 summarises the per-site medians.

- subject: Table 1 summarises the per-site medians
- relation: `increases`
- object: Table 1 summarises the per-site medians.
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “Table 1 summarises the per-site medians.”
- locator: p1 / p0001_b023#f21 / u0022 / 62:102 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/e21cdfcfeb8565df (hash e21cdfcfeb8565df…)
- uncertainty: fixture harness output; not a model judgement

### a0016 — The courtyard site improved least because its temperature range was only 9 degrees.

- subject: The courtyard site improved least because
- relation: `causes`
- object: only 9 degrees
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “The courtyard site improved least because its temperature range was only 9 degrees.”
- locator: p1 / p0001_b023#f21 / u0022 / 103:186 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/3c532510b99ae1f2 (hash 3c532510b99ae1f2…)
- uncertainty: fixture harness output; not a model judgement

### a0017 — The results suggest that most thermal drift is deterministic and can be modelled from a single on-board sensor.

- subject: The results
- relation: `is_associated_with`
- object: most thermal drift is deterministic and can be modelled from a single on-board sensor
- type: theoretical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “The results suggest that most thermal drift is deterministic and can be modelled from a single on-board sensor.”
- locator: p1 / p0001_b025#f23 / u0024 / 0:111 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/c5a0758b38248801 (hash c5a0758b38248801…)
- uncertainty: fixture harness output; not a model judgement

### a0018 — This matters for low-cost networks that cannot afford survey-grade hardware at every node.

- subject: This matters for low-cost networks that
- relation: `is_associated_with`
- object: low-cost networks that cannot afford survey-grade hardware at every node
- type: theoretical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “This matters for low-cost networks that cannot afford survey-grade hardware at every node.”
- locator: p1 / p0001_b025#f23 / u0024 / 112:202 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/3e69ed5f5b02aa5b (hash 3e69ed5f5b02aa5b…)
- uncertainty: fixture harness output; not a model judgement

### a0019 — Finally, the 24-hour warm-up requirement means the method cannot be used in short surveys that last less than a day.

- subject: Finally, the 24-hour warm-up requirement means
- relation: `requires`
- object: last less than a day
- type: empirical · confidence 0.6 (extracted offline by the fixture harness from the quoted sentence)
- qualifiers: condition=as reported for the evaluated setup; population=not reported
- evidence: “Finally, the 24-hour warm-up requirement means the method cannot be used in short surveys that last less than a day.”
- locator: p1 / p0001_b029#f27 / u0028 / 0:116 · role direct · verbatim True
- nanopub: https://w3id.org/np/local/c11799379fb00b54 (hash c11799379fb00b54…)
- uncertainty: fixture harness output; not a model judgement
