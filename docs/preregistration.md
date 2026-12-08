# Pre-registration and analysis plans

Every analysis plan of this project, in the form it had **before** the analysis it governs was
run. The texts are copied verbatim from the original planning documents, except that heading
levels were adjusted and references to working documents that are not part of this repository
were removed; results are not included. Where each plan led, and what came out, is described in
[process.md](process.md).

| Plan | Fixed | Computed | Status |
|---|---|---|---|
| Phase 1 rules: repeat test, usability (Gate 1a) | 2026-10-18 02:23 | 2026-10-19 / 22 | Pre-registered |
| Phase 2 analysis and Gate 1 | 2026-10-22 11:49 (approved 11:58) | 12:02 onwards | Pre-registered |
| Phase 2 amendment 1 | 2026-10-22 12:48 | 12:56 onwards | Pre-registered amendment, before any relationship result was viewed |
| Exploratory shape analysis | 2026-10-22 14:47 | 14:55 | Post hoc (after Gate 1), plan fixed before computing |
| Robustness checks A–D, B2 | 2026-10-22 15:10, B2 15:13 | 15:18 | Post hoc, plan fixed before running |
| Supplementary topic "sex" | — | 2026-11-10 | Not pre-registered (Part 4) |
| Comparison with earlier studies | — | 2026-12-07 | Not pre-registered (Part 4) |

Times are Europe/Amsterdam (CEST). The original commits (e.g. `5f65c77` for the Phase 2
pre-registration) belong to the development history, which is not part of this repository.

---

## Part 1 — Phase 1 rules (data collection)

> **Repeat pulls: test, then decide (pre-registered).** Day 0: all series once. Days +1 and +2: re-pull 20 fixed series (DE, US, BR, JP, IN × divorce, breakup, dating_app, ice_cream). If any differs in ≥1 week → repeats 1–4 for all primary series on separate days. If all are identical → n_pulls = 1, the CV criterion is "not applicable", reported as a limitation.

> **Gate 1a usability (pre-registered).** Red (unusable): >20% zero weeks, mean CV > 0.25 (if repeats exist), or < 10 distinct values. Amber (usable with caveat): keyword mode, low Google share (TR, JP), resolution pending review, or keyword–entity profile correlation r < 0.5. Otherwise green. Gate 1a = (green + amber) / 616 ≥ 80%, also reported for relationship families alone.

---

## Part 2 — Phase 2 pre-registration (Gate 1)

Written down and committed before any Phase 2 metric was computed;
sections A–C fixed, section C2 added by amendment 1. Section labels (B3, B4, C2, …) are the ones
used in the generated tables. Phase 1 results are in
[results/phase_1_tables.md](../results/phase_1_tables.md) and [process.md](process.md) step 2.

### A. What was already known before pre-registration

Phase 1 work exposed some information about the data. Disclosed so readers can judge the
pre-registration:

- Seasonal strength F_s of the **placebo** topics and of the anchor `google_translate`, per
  country: placebo medians 0.28–0.78; the anchor is above the placebo median in AU, EG, US, ZA
  (Phase 1 anchor check).
- Pure Gaussian noise gives F_s ≈ 0.30 with the same STL settings.
- **Split-half reliability of the 52-week profiles of formation and dissolution topics**
  : in 76 of 168 entity–keyword pairs at least one profile has reliability < 0.5; the
  median entity reliability is 0.52 in the "agree" group and 0.16 in the "weak seasonality" group.
- Individual series were looked at while checking data quality (e.g. ID boyfriend/girlfriend
  peak in late July; DE divorce in repeat-noise checks).

**Not computed before this commit:** F_s, peak weeks, p-values or q-values of any formation,
dissolution or control topic.

### B. Pre-registered analysis

#### B1. Data

- Series: the **563 usable series** (green + amber) from Phase 1 (`data/interim/series_status.csv`
  at commit `fd87763`); the 53 red series are excluded.
- Values: `series_agg.mean`, the mean of 5 pulls on 5 days, 260 weeks 2021-10-10 … 2026-09-27.
- Transformation: y = log(1 + mean).

#### B2. Per-series metrics

| Metric | Definition |
|---|---|
| STL | statsmodels `STL(y, period=52, seasonal=7, robust=True)`, other settings default |
| Seasonal strength | F_s = max(0, 1 − Var(R) / Var(S + R)) |
| Seasonal profile | mean of the STL seasonal component per ISO week 1–52 (week 53 merged into 52) |
| Peak / trough week | ISO week of the profile maximum / minimum |
| Amplitude | max − min of the profile (log scale); also reported as the peak-to-trough ratio exp(amplitude) |
| Dominant period | Lomb–Scargle periodogram (`scipy.signal.lombscargle`) of y − trend, mean removed, 2,000 frequencies from 1/260 to 1/4 cycles per week; period at maximum power. Labelled *annual* if 48–56 weeks, *semi-annual* if 24–28 weeks |
| F_s confidence interval | Moving-block bootstrap of the STL remainder: block length 13 weeks, B = 999, seed 20261022; y* = trend + seasonal + resampled remainder, STL refitted, 95% percentile interval. For formation, dissolution and control series. Descriptive, not used for the gate |

#### B3. Placebo null and test

With 17–18 usable placebos per country, a within-country empirical p-value cannot go below
1/19 ≈ 0.053, so no topic could pass after FDR correction. The null is therefore **pooled across
countries after standardizing within each country**:

1. P_c = usable placebo series in country c (all 18 placebos; 17 in EG, where `toilet_paper` is red).
2. For a tested series s in country c: z(s) = (F_s(s) − mean F_s(P_c)) / sd F_s(P_c).
3. For each placebo p in P_c, leave-one-out: z(p) = (F_s(p) − mean F_s(P_c \ p)) / sd F_s(P_c \ p).
4. Pooled null N = all placebo z values (251 series).
5. One-sided empirical p-value: p(s) = (1 + #{z ∈ N : z ≥ z(s)}) / (1 + |N|). Smallest possible
   p = 1/252 ≈ 0.004. z(s) is reported as the pooled z-score.
6. Also reported (descriptive): whether F_s(s) exceeds the 95th percentile (type 7) of F_s(P_c).

**Benjamini–Hochberg**, q = 0.05, applied separately to two families of tests:

- **Primary family:** all usable formation and dissolution series (170).
- **Control family:** all usable climate- and calendar-control series (128).

Placebos are not tested (they form the null); the anchor is reported descriptively.

**Sensitivity analyses** (reported, they do not change the decision; any difference is stated
prominently):

- S1: null without `dictionary` and `calculator` (school-term placebos).
- S2: gate computed without TR and JP (low Google share).

#### B4. Positive-control check (pipeline check, not part of the gate)

Hemisphere groups: **N = DE, NL, GB, US, PL, TR, EG, JP; S = BR, AR, AU, ZA.** IN and ID are
excluded from the hemisphere comparisons because their population centroids are tropical
(21°N, 5°S).

| Check | Pass criterion |
|---|---|
| C1 Climate controls exceed the null | > 50% of usable climate-control series significant (control family, q ≤ 0.05) |
| C2 Calendar controls exceed the null | > 50% of usable calendar-control series significant |
| C3 Climate controls flip | For each climate control usable in ≥ 3 countries of each group: circular-mean peak week per group, Δ = circular distance (0–26 weeks). Pass if Δ ≥ 18 weeks for at least two-thirds of the evaluable climate controls |
| C4 Calendar controls do not flip | Same Δ for calendar controls; pass if Δ ≤ 8 weeks for at least two-thirds of the evaluable calendar controls |

If any of C1–C4 fails, the pipeline is treated as broken: diagnose and report before Gate 1 is
evaluated.

#### B5. Circular statistics (descriptive)

Angle θ = 2π · (peak week − 1) / 52. Per family (formation, dissolution, climate control,
calendar control) and per group (N, S, tropical = IN + ID, all): circular mean (as an ISO week),
mean resultant length R, Rayleigh test (Z = nR², p with the standard finite-sample approximation).
Computed for (i) all usable series and (ii) significant series only.

#### B6. Formation vs dissolution (descriptive)

Per country: z-score each usable topic's 52-week seasonal profile and average them into a
formation composite and a dissolution composite. Circular cross-correlation at lags −26 … +26
weeks; report the maximum correlation and its lag (positive lag = dissolution peaks after
formation). Also pooled over countries.

#### B7. Gate 1 (pre-registered; user decisions)

- A series is **significant** if q ≤ 0.05 in the primary family under the primary null
  (all placebos).
- A family (formation, dissolution) **passes in a country** if ≥ 1 of its usable topics there
  is significant.
- A family **passes overall** if it passes in ≥ 60% of the countries where it has ≥ 1 usable
  topic (currently all 14, so ≥ 9 countries). TR and JP count like the other countries.
- **PASS:** both families pass overall. **PARTIAL:** exactly one passes; later phases continue
  with that family, in the countries where it passed. **FAIL:** neither passes; the null result
  is written up and the project pivots to explaining it.

### C. Deviations from the original plan (decided before computing)

| Original plan | Here | Reason |
|---|---|---|
| Empirical p-value per country | Pooled, within-country standardized placebo null | Per-country p-values cannot go below 0.053 with 18 placebos |
| BH across country × topic | Two BH families: relationship topics, controls | Strong control topics would otherwise lower the BH threshold for relationship topics |
| "≥ 60% of countries" for formation and/or dissolution | Evaluated per family; PASS needs both, PARTIAL one | User decision; matches "continue with families that passed" |
| "Most countries" (controls) | > 50% of usable series | Made explicit |
| ~26-week hemisphere phase difference | Δ ≥ 18 weeks (climate), Δ ≤ 8 weeks (calendar); IN and ID excluded | Made explicit; tropical centroids |
| F_s compared with the placebo null (step 2) | Primary test on log seasonal amplitude plus a year-shift noise guard; F_s test kept as secondary | Amendment 1 (C2): F_s cannot separate the positive controls from the placebos |

### C2. Amendment 1 — primary test changed after the control check failed (2026-10-22)

Decided by the user **before any formation or dissolution result was looked at**.
Those results had been computed under B3 but were not inspected; all diagnostics used control and
placebo series only.

**Why.** The pre-registered control check failed: only 21% of climate and 33% of calendar
controls beat the placebo null on F_s (C1/C2 require > 50%), although C3/C4 passed cleanly.
Most placebos share a small but very regular year-end holiday dip, and F_s measures regularity
relative to noise rather than the size of the seasonal swing, so F_s cannot separate the controls
(peak-to-trough ratio ~4) from the placebos (~1.4). Seen during the diagnosis (controls only):
log-SNR transform of F_s 22% / 59% significant; log amplitude 88% / 67%; log amplitude with
the noise guard below 85% / 67%.

**Replaces B3 as the primary test** (B3 with F_s is kept and reported as a secondary analysis,
including the Gate 1 result it would give):

1. **Statistic:** log of the seasonal amplitude from B2 (max − min of the 52-week STL seasonal
   profile, log scale). Placebo null exactly as in B3 steps 1–5, with log amplitude in place of
   F_s (within-country z, leave-one-out for placebos, pooled null of 251, one-sided empirical p).
   BH within the same two families → q_amp.
2. **Noise guard (per series):** y − STL trend split into the 5 consecutive 52-week years;
   statistic = range of the mean profile over the 5 years (by position in the year); null = 999
   random circular shifts of each year independently (seed 20261022 + series index);
   p_noise = (1 + #{null ≥ observed}) / 1000. BH within the same two families → q_noise.
   It guards against amplitude produced by noise in low-volume series: a real seasonal pattern
   lines up across years, noise does not.
3. **Significant** = q_amp ≤ 0.05 **and** q_noise ≤ 0.05.
4. Everything else unchanged: C1–C4 (C1/C2 now use this definition of significant), the Gate 1
   rule in B7, sensitivity analyses S1 (placebo null without dictionary and calculator) and S2
   (without TR and JP), the F_s bootstrap CIs (descriptive).

---

## Part 3 — Post-hoc analysis plans

Defined after Gate 1 had failed, at the user's request, to qualify the null result. They do not
change the Gate 1 decision.

### 3.1 Exploratory analysis: seasonal shape beyond the generic search rhythm

Written down and committed before computing.

#### Question

Phase 2 showed that relationship topics swing about as much over the year as everyday searches.
Do they nevertheless have a **different shape** — peaks or dips at other times of the year than
the generic rhythm shared by all searches?

Rationale: Trends values are shares of all searches, so log(value) = log(topic volume) −
log(total volume). Subtracting the typical everyday-search profile of the same country removes
the shared share effect (e.g. the Christmas dip of work-related searches) and leaves the
topic's own seasonality.

#### Method (fixed)

Inputs: the Phase 2 tables (`seasonal_profile`, `stl_components`, `series_agg`) for the 563
usable series; nothing is recomputed from the raw data.

1. **Generic profile** G_c of country c: mean of the 52-week seasonal profiles (log scale, ISO
   weeks) of the usable placebos in c.
2. **Excess profile** of a tested series s in c: E_s = P_s − G_c. For each placebo p, a
   leave-one-out excess E_p = P_p − mean of the other placebos in c (this forms the null).
3. **Statistic:** log of the excess amplitude, log(max E − min E).
4. **Placebo null:** as in Phase 2 (B3 steps 1–5): within-country z against the placebo
   excess amplitudes (leave-one-out for placebos), pooled over countries (251 values).
   **Primary p-value: one-sided, from a normal approximation of the pooled placebo z
   distribution** (the empirical p-value, floor 1/252, is reported as well; Phase 2 showed the
   floor makes BH across 170 tests too coarse).
5. **Noise guard on the excess:** d = log(1 + value) − STL trend − G_c(ISO week), split into the
   five 52-week years; range of the mean over years vs 999 random independent circular shifts of
   each year (seed 20261022 + series index); p_noise as in amendment 1.
6. **Significant** = BH q ≤ 0.05 for the excess-amplitude test **and** BH q ≤ 0.05 for the
   noise guard; BH within two families (formation + dissolution: 170 series; climate + calendar
   controls: 128 series).
7. **Control check (must pass before interpreting relationship results):** > 50% of
   climate-control series and > 50% of calendar-control series significant. If it fails, the
   relationship results are reported but not interpreted.
8. **Decision rule for interpretation** (same structure as Gate 1): a family has an excess shape
   in a country if ≥ 1 of its usable topics is significant there; the family shows a shape
   difference overall if this holds in ≥ 60% of countries. Both families: shape difference for
   relationship topics; one: for that family only; neither: no shape difference.
9. **Descriptive:** correlation of each P_s with G_c (shape similarity); peak and trough week of
   E_s; circular mean, R and Rayleigh test of excess peak weeks per family and hemisphere
   (North, South, tropical as in Phase 2); median excess in ISO weeks 52 and 1.

### 3.2 Robustness checks of the null result

Defined and recorded before running.

> **Methodology review of the null result (user request): four robustness checks, defined before running** (post hoc; they qualify the interpretation, not Gate 1). **A Sensitivity (injection–recovery):** multiply every usable relationship series by 1 + a·cos(2π(ISO week − 2)/52) (winter peak in the North), a = 0.05, 0.10, 0.20, 0.30, 0.50 (peak-to-trough 1.11–3.0), rerun the primary test against the unchanged placebo null; report the share significant and the Gate 1 decision; minimum detectable effect = smallest a with formation passing (≥ 60% of countries). **B Pooled family test:** per country, mean primary z of formation (dissolution) minus mean z of the placebos; averaged over countries; one-sided p from 10,000 within-country label permutations; α = 0.025 per family (Bonferroni over two families); also for the excess-shape z. **C Household placebo null:** primary test and gate with only household placebos (toothbrush, toilet paper, light bulb, battery, scissors, screwdriver, plumber, phone charger) instead of all 18. **D Event weeks:** log ratio of the raw weekly value in the event week to the mean of weeks ±2 … ±5 (averaged over years) for Valentine's Day (all countries except BR), Dia dos Namorados (BR), Christmas week and the first week of January; z vs the country's placebos; pooled one-sided p by within-country permutation as in B.

> **Follow-up to check B (added after seeing B, before running it):** B compares raw amplitudes, but relationship series are noisier than placebos and noise inflates the range of a mean profile, so B is biased towards a family difference. Check B2: per series, noise-expected amplitude E0 = mean range of the year-shift permutations (999, as in the noise guard) of (log value − STL trend); debiased amplitude = observed − E0; pooled stratified permutation test formation/dissolution vs placebos as in B (α = 0.025 per family).

---

## Part 4 — Not pre-registered: supplementary topic

The supplementary analysis of the topic "sex" ([process.md](process.md) step 6) had
**no plan fixed before computing**. It applies the methods above unchanged (Part 2 B2–B7 with
amendment C2, Part 3.1 and check D of Part 3.2) to one more topic, chosen after the main results
were known. The exclusion window for the one-off burst of early 2022 was set after inspecting
the data.

The comparison with Markey and Markey (2013) and Wood et al. (2017) ([process.md](process.md)
step 7) likewise had no plan fixed before computing: their methods were applied to our data after
all other results were known, to relate the results to the earlier studies.
