# Methods

A complete technical description of every method used, with the definitions, formulas,
parameters and seeds as implemented in `src/cuffing/`. The order of the work and its outcomes are
in [process.md](process.md); the plans as fixed before computing are in
[preregistration.md](preregistration.md).

Notation: $c$ = country, $s$ = series (one topic in one country), $t$ = week in the analysis
window ($t = 1 … 260$), $w$ = ISO week of the year ($1 … 52$).

**Contents**

1. [What "seasonal cycle" means here](#1-what-seasonal-cycle-means-here)
2. [Data](#2-data)
3. [Data quality (Gate 1a)](#3-data-quality-gate-1a)
4. [Per-series metrics](#4-per-series-metrics)
5. [The placebo null and the primary test](#5-the-placebo-null-and-the-primary-test)
6. [Positive controls and Gate 1](#6-positive-controls-and-gate-1)
7. [Timing and co-movement](#7-timing-and-co-movement)
8. [Post hoc: seasonal shape beyond the generic rhythm](#8-post-hoc-seasonal-shape-beyond-the-generic-rhythm)
9. [Post hoc: robustness checks](#9-post-hoc-robustness-checks)
10. [Supplementary topic](#10-supplementary-topic)
11. [Comparison with earlier studies](#11-comparison-with-earlier-studies)
12. [Reproducibility](#12-reproducibility)
13. [Methodological limitations](#13-methodological-limitations)

---

## 1. What "seasonal cycle" means here

A **seasonal cycle** is a pattern that repeats at the same time every year and is larger than
the yearly rhythm that all Google searches share. A series has one only if all three hold:

1. **A yearly profile exists**: the 52-week seasonal component of the series (section 4).
2. **It is larger than everyday searches'**: the profile's amplitude exceeds that of the placebo
   topics of the same country (section 5).
3. **It recurs every year**: the pattern lines up across the five years (the noise guard,
   section 5.3).

Not counted as a seasonal cycle:

- **The generic rhythm.** Trends values are shares of all searches, so every series, placebos
  included, carries a common yearly swing (median peak-to-trough ratio 1.43, mostly dips at the
  turn of the year and in school holidays). Only a swing beyond that rhythm counts.
- **Short calendar events.** A one-week rise that recurs every year (e.g. Valentine's Day)
  changes the profile's range little; event weeks are tested separately (section 9.4).
- **One-off events.** They do not recur, so the noise guard rejects them.
- **Small cycles.** The design detects a cycle of about ±30% beyond the generic rhythm, not
  ±20% (section 9.1).

---

## 2. Data

### 2.1 Source

Google Trends Research API v1beta (`trends.googleapis.com`), method `graph` for time series and
`topTopics` for topic resolution. Values are integers 0–100, normalized so that the
largest value across all terms of one request is 100. A request over five years returns weekly
values for Sunday-start weeks, including the current incomplete week (dropped).

### 2.2 Window and weeks

- 260 weeks (52 × 5), 2021-10-10 … 2026-09-27, frozen before the first pull; requested as
  `startDate=2021-10`, `endDate=2026-09`; weeks outside the window are trimmed.
- Weeks are Sunday-start and calendar-aligned (not shifted between hemispheres).
- **ISO week of a Sunday-start week** = ISO week of its Monday (6 of its 7 days); ISO week 53 is
  merged into 52.

### 2.3 Countries and topics

14 countries and 44 topics in 5 families plus the anchor; see
[config/countries.yaml](../config/countries.yaml), [config/topics.yaml](../config/topics.yaml)
and [process.md](process.md) step 1. Hemisphere groups for the comparisons: North = DE, NL, GB,
US, PL, TR, EG, JP; South = BR, AR, AU, ZA; tropical (excluded from hemisphere comparisons) = ID,
IN, whose population centroids lie within 23.44° of the equator.

### 2.4 Topic resolution

Topics are Knowledge Graph entities (language-independent). For each topic, `topTopics` was
queried with its first keyword in one representative country per language (de DE, nl NL, en GB,
pl PL, pt BR, es AR, tr TR, ar EG, id ID, hi IN, ja JP).

- **Title similarity** of a candidate to the topic label: 1.0 if the title contains every word of
  the label; otherwise the `difflib` ratio of the normalized strings.
- Per language, the best candidate with similarity ≥ 0.8 is chosen.
- **Automatic resolution** if the same entity is chosen in at least 8 of 11 languages; otherwise
  the topic is reviewed by hand (16 topics).
- Topics without a suitable entity (2) are measured by **keyword mode**: one OR-expression
  (`a + b + …`) of all keyword fallbacks of the country's languages.

### 2.5 Requests

- **Primary pulls:** one topic per request, so each series has full 0–100 resolution. All
  seasonality analyses use these. Seasonality metrics do not depend on the scale.
- **Bridge pulls** (≤ 4 topics + anchor) estimate cross-topic volume only; not used in the
  analyses.
- Every raw response is stored append-only with
  `request_hash = SHA-256(backend, normalized parameters, repeat index)`.

### 2.6 Repeat pulls and aggregation

- The API samples: the same request on different days returns different values. By the
  pre-registered repeat test, every primary series was pulled 5 times, on 5 consecutive days
  (18–22 Oct 2026).
- Per week: $x_{s,t}$ = mean of the 5 pulls; $sd_{s,t}$; coefficient of variation
  $CV_{s,t} = sd_{s,t} / x_{s,t}$ (undefined where $x_{s,t} = 0$).
- All analyses use $x_{s,t}$.

---

## 3. Data quality (Gate 1a)

Pre-registered rules, per series:

| Status | Rule |
|---|---|
| Red (unusable) | share of weeks with $x_{s,t} = 0$ > 0.20; **or** mean over weeks of $CV_{s,t}$ > 0.25; **or** fewer than 10 distinct weekly values |
| Amber (usable, with caveat) | keyword mode; **or** country's Google share < 80% (TR, JP); **or** topic resolution still pending review; **or** entity and keyword profiles disagree (below) |
| Green | otherwise |

**Gate 1a:** (green + amber) / 616 ≥ 80%. Result: 563 usable (91.4%).

**Keyword-vs-entity check** For formation and dissolution topics, the entity
series and the keyword OR-expression were compared on their 52-week mean profiles of the
*seasonal index* (value ÷ centred 52-week rolling mean, at least 26 weeks): Pearson $r$ < 0.5 →
amber. A diagnostic split-half reliability (profiles of odd vs even ISO years, Pearson $r$,
Spearman–Brown corrected $2r/(1+r)$) separates genuine disagreement from weak seasonality.

---

## 4. Per-series metrics

For every usable series (pre-registration B2):

| Quantity | Definition |
|---|---|
| Transform | $y_t = \log(1 + x_t)$ |
| Decomposition | STL (Cleveland et al. 1990), `statsmodels.tsa.seasonal.STL`: period 52, seasonal smoother 7, robust = true; defaults otherwise (trend smoother 101 weeks, low-pass 53). $y_t = T_t + S_t + R_t$ |
| Seasonal profile | $P(w)$ = mean of $S_t$ over the weeks $t$ with ISO week $w$ ($w = 1 … 52$) |
| Peak / trough week | $\arg\max_w P(w)$ / $\arg\min_w P(w)$ |
| **Amplitude** | $A = \max_w P(w) - \min_w P(w)$ (log scale) |
| Peak-to-trough ratio | $e^{A}$ (1.5 = the peak week is 50% above the trough week, net of trend) |
| Seasonal strength | $F_s = \max\left(0,\ 1 - \operatorname{Var}(R) / \operatorname{Var}(S + R)\right)$ (Wang et al. 2006) |
| $F_s$ interval (descriptive) | moving-block bootstrap of $R$: blocks of 13 weeks drawn uniformly with replacement until 260 weeks are filled; $y^* = T + S + R^*$; STL refitted; B = 999; 2.5th and 97.5th percentiles; seed 20261022 + series index |
| Dominant period (descriptive) | Lomb–Scargle periodogram (`scipy.signal.lombscargle`) of $y - T$ (mean removed), $t = 0 … 259$, 2,000 linearly spaced frequencies from 1/260 to 1/4 cycles per week; period = 1 / frequency of maximum power. "Annual" if 48–56 weeks, "semi-annual" if 24–28 |

The trend smoother (101 weeks) is much longer than the cycle, so annual seasonality is not
absorbed into the trend. Robust STL on pure Gaussian noise gives $F_s ≈ 0.30$, so
$F_s$ is only interpretable relative to the placebos.

---

## 5. The placebo null and the primary test

### 5.1 Within-country standardization, pooled null (B3)

With 17–18 placebos per country, a within-country empirical p-value cannot fall below
1/19 ≈ 0.053. The null is therefore pooled across countries after standardizing within each
country. For a statistic $u$ (log amplitude for the primary test, $F_s$ for the secondary):

- $\mathcal{P}_c$ = usable placebos of country $c$ (18; 17 in EG).
- Tested series $s$ in $c$: $z_s = \dfrac{u_s - \operatorname{mean}_{p \in \mathcal{P}_c} u_p}{\operatorname{sd}_{p \in \mathcal{P}_c} u_p}$ (sample sd, ddof = 1).
- Placebo $p$, leave-one-out: $z_p = \dfrac{u_p - \operatorname{mean}(\mathcal{P}_c \setminus p)}{\operatorname{sd}(\mathcal{P}_c \setminus p)}$.
- Pooled null $N$ = all placebo $z_p$ (251 values).
- One-sided empirical p-value: $p_s = \dfrac{1 + \#\{z \in N : z \ge z_s\}}{1 + |N|}$; minimum 1/252 ≈ 0.004.
- Post-hoc parametric p-value, without that floor:
  $p_s = 1 - \Phi\left((z_s - \bar{N}) / \operatorname{sd}(N)\right)$.

### 5.2 Multiple testing

Benjamini–Hochberg (q = 0.05; `statsmodels` `fdr_bh`), applied separately in two families:
**relationship topics** (formation + dissolution, 170 series) and **controls** (climate +
calendar, 128 series), and separately for each p-value type. Placebos are not tested; the anchor
is descriptive.

### 5.3 Noise guard (amendment 1, C2)

Does the seasonal pattern line up across years?

1. $d_t = y_t - T_t$, cut into the five consecutive 52-week blocks $d_{k,j}$ ($k$ = block
   1 … 5, $j$ = position 1 … 52 within the block).
2. Statistic: $G = \max_j \bar{d}_{\cdot j} - \min_j \bar{d}_{\cdot j}$, the range of the mean over
   blocks.
3. Null: 999 draws, each block circularly shifted by an independent uniform offset 0 … 51; $G$
   recomputed.
4. $p_{noise} = \dfrac{1 + \#\{G^* \ge G\}}{1000}$; seed 20261022 + series index.

A seasonal pattern sits at the same position in every block and survives averaging; noise and
one-off events do not.

### 5.4 Significance

Primary test (amendment 1): **significant** if $q_{amp} \le 0.05$ **and** $q_{noise} \le 0.05$,
where $q_{amp}$ comes from the log-amplitude test (5.1) and $q_{noise}$ from the noise guard
(5.3). Secondary test (the originally registered one): $q$ of the $F_s$ test ≤ 0.05.

**Sensitivity analyses** (pre-registered): S1, placebo set without dictionary and calculator
(school-term placebos); S2, all tests recomputed without TR and JP (low Google share).

---

## 6. Positive controls and Gate 1

### 6.1 Positive-control checks (B4; before Gate 1)

| Check | Pass criterion |
|---|---|
| C1 | > 50% of usable climate-control series significant (control family) |
| C2 | > 50% of usable calendar-control series significant |
| C3 | For each climate control usable in ≥ 3 countries of each hemisphere group: circular-mean peak week per group (section 7.1), $\Delta$ = circular distance between them (0–26 weeks). Pass if $\Delta \ge 18$ for at least two-thirds of evaluable climate controls |
| C4 | Same $\Delta$ for calendar controls; pass if $\Delta \le 8$ for at least two-thirds |

If any check fails, the pipeline is diagnosed before Gate 1 is evaluated. Under the original
$F_s$ test C1 and C2 failed, which led to amendment 1.

### 6.2 Gate 1 (B7)

- A family (formation, dissolution) **passes in a country** if at least one of its usable topics
  there is significant.
- It **passes overall** if it passes in ≥ 60% of the countries where it has a usable topic.
- **PASS** if both families pass; **PARTIAL** if one does; **FAIL** if neither.

---

## 7. Timing and co-movement

### 7.1 Circular statistics of peak weeks (B5)

- Angle $\theta = 2\pi (w_{peak} - 1) / 52$.
- Mean direction $\bar\theta = \operatorname{atan2}\left(\sum \sin\theta, \sum \cos\theta\right)$,
  reported as an ISO week.
- Mean resultant length $R = \left|\sum e^{i\theta}\right| / n$ (0 = spread out, 1 = all
  peaks in the same week).
- Rayleigh test: $Z = nR^2$, $p \approx \exp\left(\sqrt{1 + 4n + 4(n^2 - R_n^2)} - (1 + 2n)\right)$
  with $R_n = nR$ (Zar 2010, eq. 27.4).
- Circular distance between two weeks: $\min(|a - b| \bmod 52,\ 52 - |a - b| \bmod 52)$.

Reported per family × group (North, South, tropical, all), for all usable and for significant
series.

### 7.2 Formation vs dissolution (B6)

Per country: each usable topic's profile $P(w)$ is z-scored (population sd); the formation and
dissolution composites are the means of their topics' z-profiles. Circular cross-correlation
$r(\ell) = \operatorname{corr}\left(F(w), D(w + \ell)\right)$ for $\ell = -26 … +26$; a positive
lag at the maximum means dissolution peaks after formation. Also pooled over countries.

### 7.3 Turn of the year (descriptive)

Mean of $P(w)$ over ISO weeks 52 and 1, as a percentage: $100\,(e^{P} - 1)$.

---

## 8. Post hoc: seasonal shape beyond the generic rhythm

Plan fixed before computing ([preregistration.md](preregistration.md) 3.1).

1. **Generic profile** $G_c(w)$ = mean of the usable placebos' profiles $P(w)$ in country $c$.
2. **Excess profile** $E_s(w) = P_s(w) - G_c(w)$; for placebo $p$, leave-one-out
   $E_p(w) = P_p(w) - \operatorname{mean}_{q \in \mathcal{P}_c \setminus p} P_q(w)$.
3. Statistic $u_s = \log\left(\max_w E_s - \min_w E_s\right)$.
4. Null and $z$ as in 5.1; **primary p parametric** (5.1), empirical p reported as well.
5. Noise guard as in 5.3 on $d_t = y_t - T_t - G_c(w_t)$ (leave-one-out $G$ for placebos).
6. Significant if BH $q \le 0.05$ for both tests, same two families.
7. Control check first: > 50% of climate and of calendar controls significant.
8. Decision rule as Gate 1 (≥ 1 topic per country; ≥ 60% of countries).
9. Descriptive: $\operatorname{corr}(P_s, G_c)$; peak week of $E_s$ with circular statistics;
   mean profiles of placebos, formation and dissolution by hemisphere in ISO weeks 26–35 and
   51–2, against the population share on school summer break from the calendar covariates
   (daily share of the population on holiday, averaged per week).

---

## 9. Post hoc: robustness checks

Defined before running ([preregistration.md](preregistration.md) 3.2). Seed
20261022 throughout.

### 9.1 A: Sensitivity (injection–recovery)

Every usable relationship series is multiplied by a winter-peaking cycle of known size,
$x'_t = x_t \cdot \left(1 + a \cos\left(2\pi (w_t - 2) / 52\right)\right)$, for
$a$ = 0.05, 0.10, 0.20, 0.30, 0.50, i.e. a peak-to-trough ratio $(1 + a)/(1 - a)$ = 1.11, 1.22,
1.50, 1.86, 3.00. The metrics (section 4) and the noise guard (seed 20261022 + series index)
are recomputed, and the primary test and Gate 1 are rerun against the unchanged placebo null.
The minimum detectable effect is the smallest $a$ at which the formation family passes Gate 1.

### 9.2 B, B2: Pooled family test

Stratified permutation test of a family (formation or dissolution) against the placebos:

- Per country, $D_c$ = mean of $u$ over the family's series − mean of $u$ over the placebos.
- Statistic $\bar D$ = unweighted mean of $D_c$ over countries.
- Null: family and placebo labels permuted within each country, 10,000 times;
  $p = (1 + \#\{\bar D^* \ge \bar D\}) / 10{,}001$; one-sided; $\alpha$ = 0.025 per family
  (Bonferroni over two families).
- **B:** $u$ = log amplitude, and log excess amplitude (section 8).
- **B2 (noise-corrected):** $u = G - G_0$, where $G$ is the noise-guard statistic of the series
  (5.3) and $G_0$ its mean over the 999 year-shift permutations, i.e. the range expected from
  noise alone. Noisier series have a larger $G_0$; B2 removes that bias from B.

### 9.3 C: Household placebos

The primary test and Gate 1 with only the 8 household placebos (toothbrush, toilet paper,
light bulb, battery, scissors, screwdriver, plumber, phone charger) forming the null.

### 9.4 D: Event weeks

For an event date, the event week is the Sunday-start week containing it. Per series and year:
$r = \log\left(\dfrac{x_e + 1}{\operatorname{mean}(x_{e \pm 2}, x_{e \pm 3}, x_{e \pm 4}, x_{e \pm 5}) + 1}\right)$,
on the raw weekly values, averaged over the years 2021–2026 for which the event week and its
eight comparison weeks all lie in the window. Events: Valentine's Day (14 Feb; all countries except BR), Dia dos Namorados (12 Jun;
BR only), Christmas (25 Dec), New Year (1 Jan).

- **Country level** (the reported test): $\Delta_c$ = mean $r$ of the family's series − mean
  $r$ of the country's placebos, reported as $100\,(e^{\Delta_c} - 1)$ %; one-sided binomial
  sign test (p = 0.5) on the number of countries with $\Delta_c > 0$.
- Series level: stratified permutation as in 9.2 (10,000). It overstates the evidence because
  topics within a country are correlated, so the country level is the reported summary.

---

## 10. Supplementary topic

Not pre-registered ([process.md](process.md) step 6). The topic "sex", entity
"Human sexual activity" (`/m/08_4ns`), chosen by hand from `topTopics` in the 11 languages
(no entity met the automatic rule of 2.4). Differences from the main analysis:

- **Data:** configured in `settings.yaml` (`supplementary`), not in `topics.yaml`; stored in the
  raw-response table without a pull-plan entry, so it does not enter Phase 1 or Phase 2. At most
  one pull per country per day, up to 5, averaged; so far 1 pull per country (10 Nov 2026).
- **Quality:** the rules of section 3 (CV rule only when more than one pull exists).
- **Tests:** sections 5–7 against the stored placebo results of the main analysis (same 251-value
  null); Benjamini–Hochberg over the topic's 14 countries only; excess shape as in section 8;
  event weeks as in 9.4 at the country level.
- **One-off burst:** a simultaneous burst from 2022-01-23 to 2022-02-27 in 10 of 14 countries
  was found on inspection. Event weeks are reported with and without event instances whose event
  or comparison weeks fall in that period (for the topic and the placebos alike).

---

## 11. Comparison with earlier studies

Exploratory, not pre-registered: two checks that apply the methods of earlier Google Trends
studies to our data ([process.md](process.md) step 7). Code: `src/cuffing/analysis/literature.py`,
command `cuffing literature-checks`, output
[results/literature_checks_tables.md](../results/literature_checks_tables.md). Both are
deterministic (no random procedures).

### 11.1 Markey and Markey (2013): six-month harmonic

For every usable series and the supplementary topic:

1. Weekly values are averaged by calendar month (month of the week's Sunday); only the complete
   months 2021-11 … 2026-08 are used (58 months).
2. Monthly values are expressed as % deviation from the series mean,
   $y_m = 100\,(x_m / \bar{x} - 1)$, and a linear trend in $m$ is removed (least squares).
3. A cosine with a period of 6 months is fitted by least squares,
   $y_m = \mu + a \cos(2\pi m / 6) + b \sin(2\pi m / 6) + e_m$.
4. Reported: $R^2$; the F-test p-value (2 and $n - 3$ degrees of freedom); the amplitude
   $\sqrt{a^2 + b^2}$ in % of the mean; the two peak months. The same fit with a 12-month period
   is reported for comparison.

Summaries: median $R^2$ and the share of series with $p < .01$ per family, for all 14 countries
and for the United States (their study's country).

### 11.2 Wood et al. (2017): Ramadan and Eid al-Fitr

For Turkey, Egypt and Indonesia, 2022–2026 (Hijri years 1443–1447; dates from the Umm al-Qura
calendar via `hijridate`):

- **Ramadan:** log ratio of the mean of the three full Ramadan weeks (weeks +1 to +3 after the
  Sunday-start week containing 1 Ramadan) to the mean of the 8 weeks before Ramadan.
- **Eid al-Fitr:** log ratio of the week containing Eid al-Fitr to the mean of weeks +2 to +5
  after it. The weeks before Eid are not used, because they fall in Ramadan and would inflate the
  peak.

Values $+1$ in numerator and denominator, as in section 9.4. Ratios are averaged over years and
over the topics of a family (formation, dissolution, the supplementary topic, placebos), and
reported on their own and relative to the country's placebos, as $100\,(e^{\Delta} - 1)$ %.

---

## 12. Reproducibility

- **Seeds:** 20261022 (bootstrap and noise guard: 20261022 + series index; permutation tests:
  20261022). Regenerating the outputs from the stored database reproduces the committed files
  in `results/`.
- **Software:** Python 3.11; numpy 2.4, pandas 3.0, scipy 1.17, statsmodels 0.15, duckdb 1.5,
  matplotlib 3.11, holidays 0.106, hijridate 2.6, lunardate 0.3, astral 3.2; exact versions in
  `uv.lock`.
- **Commands:** [process.md](process.md) and the [README](../README.md).

| Method | Code |
|---|---|
| Metrics, STL, noise guard, bootstrap | `src/cuffing/analysis/seasonality.py` |
| Placebo null, p-values, BH | `src/cuffing/analysis/null.py` |
| Primary/secondary tests, controls, Gate 1 | `src/cuffing/analysis/phase2.py` |
| Circular statistics, cross-correlation | `src/cuffing/analysis/circular.py` |
| Excess shape | `src/cuffing/analysis/excess.py` |
| Robustness checks A–D | `src/cuffing/analysis/robustness.py` |
| Supplementary topic | `src/cuffing/analysis/supplementary.py` |
| Comparison with earlier studies | `src/cuffing/analysis/literature.py` |
| Quality rules, keyword check | `src/cuffing/ingest/quality.py`, `aggregate.py` |
| Topic resolution | `src/cuffing/ingest/resolution.py` |

---

## 13. Methodological limitations

- **Shares, not volumes.** A seasonal pattern with the same shape as the generic rhythm cannot be
  detected, and turn-of-year effects cannot be split into genuine interest and share effects.
- **Detectable size.** About ±30% beyond the generic rhythm (9.1).
- **p-value floor.** The empirical p cannot fall below 1/252, so Benjamini–Hochberg over 170
  tests requires about 14 series beating every placebo before any is significant; the
  parametric p removes this floor.
- **Noise and amplitude.** Noise inflates the range of a mean profile, which biases raw amplitude
  comparisons towards noisier (lower-volume) series; the noise guard and B2 address this.
- **Peak weeks** of broad peaks are uncertain by a few weeks (argmax of a flat-topped profile).
- **ISO weeks** are assigned by the Monday of each Sunday-start week (6 of 7 days).
- **Post-hoc parts** (sections 8–10) qualify the result but were defined after Gate 1; the
  supplementary topic (10) has no plan fixed before computing.