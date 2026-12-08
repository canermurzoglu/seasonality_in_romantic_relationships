# Process

How the analysis was carried out, step by step: what was done, which rule decided the next
step, what came out, which command reproduces it and where its output is. Plans are quoted in
full in [preregistration.md](preregistration.md). Every method is
described in full, with formulas and parameters, in [methods.md](methods.md). Data sources are in
[sources.md](sources.md).

## Overview

**Question.** Is Google search interest in relationship **formation** (dating, crushes, new
partners) and **dissolution** (breakups, divorce) seasonal? If so, does the cycle follow the
climate (flip between hemispheres) or the cultural calendar?

**Design.** Phases run one at a time; each ends with a gate that decides whether the next one
starts. Thresholds are fixed before the data they apply to are computed.

```
Step 1  Setup                     configuration and validation
Step 2  Data collection           616 series, 5 pulls each  -> Gate 1a: >= 80% usable?   PASS (91.4%)
Step 3  Signal vs noise           pre-registered test        -> Gate 1: seasonal?          FAIL (0 of 170)
        Gate 1 FAIL -> write up the null result; later phases not started
Step 4  Post hoc: seasonal shape beyond the generic rhythm  -> no shape difference
Step 5  Post hoc: robustness of the null result             -> sensitivity, noise, placebos, events
Step 6  Supplementary (not pre-registered): topic "sex"      -> no cycle; strong holiday weeks
Step 7  Exploratory: methods of two earlier studies applied  -> their cycle also in everyday searches
```

The main work took place 18–22 October 2026, the supplementary step on 10 November 2026; all
times are Europe/Amsterdam.

---

## Step 1 — Setup (Phase 0, 18 Oct)

- **Countries** ([config/countries.yaml](../config/countries.yaml)): 14 pilot countries chosen
  to contrast hemispheres and calendars: DE, NL, GB, US, PL (North, Western-Christian calendar);
  BR, AR, AU, ZA (South); TR, EG, ID, IN (moving religious holidays); JP (East Asia).
  TR and JP have a Google search share below 80% and are flagged, not excluded.
- **Topics** ([config/topics.yaml](../config/topics.yaml)): 8 formation, 6 dissolution topics;
  6 climate controls and 5 calendar controls (known seasonality, as positive controls); 18
  placebos (everyday searches such as PDF, toothbrush, printer) forming the null; one anchor.
- **Events** ([config/events.yaml](../config/events.yaml)): holidays, religious and romantic
  dates, school breaks, COVID stringency, with date rules per country.
- `cuffing validate-config` checks every config file (types, ISO codes, Köppen classes, entity
  IDs, event scopes, Google-share flags, at least 15 placebos).

## Step 2 — Data collection (Phase 1, 18–22 Oct)

**Source.** Google Trends Research API v1beta. Values are integers 0–100, normalized to
the largest value within each request; a 5-year range returns weekly values.

**Window.** 260 Sunday-start weeks, 2021-10-10 … 2026-09-27, frozen before the first pull.

**Topic resolution** Each topic was resolved to a Knowledge Graph entity
(language-independent) with the API's top-topics method in 11 languages: 28 automatically, 16
after the user's review; 2 topics without a suitable entity (first date, getting over an ex) use
keyword OR-expressions.

**Request design** One topic per request, because a high-volume term in the same
request compresses small topics to 1–5. Separate "bridge" requests with the anchor give
cross-topic volume only; the seasonality analysis does not use them.

**Repeat pulls** The rule: re-pull 20 fixed series on days +1 and
+2; if any differs from day 0, pull every series 5 times on 5 days. All 20 differed (the API
samples; identical results minutes apart were caching), so every series was pulled on 18, 19,
20, 21 and 22 October and the 5 pulls averaged. 3,886 requests, 0 failures.

**Quality and Gate 1a** Red (unusable): more than 20% zero weeks,
mean coefficient of variation across the 5 pulls above 0.25, or fewer than 10 distinct values.
Amber (usable with caveat): keyword mode, low Google share, or keyword and entity profiles
disagreeing (r < 0.5). **Gate 1a: 563 of 616 series usable (91.4%, threshold 80%) → PASS**;
formation and dissolution 170 of 196. The 53 red series are dropped from here on.

**Covariates** Population-weighted weather, daylight,
Köppen climate shares and weekly calendar variables (holidays, school breaks, COVID stringency)
were built for later phases. Of these, only the school-break calendar is used (step 4).

| Reproduce | Output |
|---|---|
| `just phase1` (needs an API key; see the [justfile](../justfile)) | DuckDB database in `data/processed/` |
| `uv run cuffing report-phase1` | [results/phase_1_tables.md](../results/phase_1_tables.md): Gate 1a, coverage matrix, red series, sampling noise, repeat test, keyword check, anchor check, request counts |

## Step 3 — Signal vs noise (Phase 2, 22 Oct)

**Pre-registration** The full plan, thresholds and gate rule were written down
and approved before anything was computed: [preregistration.md](preregistration.md) Part 2.

**Per series** (563 usable series, log of the mean of 5 pulls). Robust STL decomposition
(period 52 weeks); the 52-week seasonal profile; its peak and trough week; its amplitude
(maximum − minimum, reported as the peak-to-trough ratio); seasonal strength F_s with a
bootstrap interval; dominant period (Lomb–Scargle).

**Placebo null.** Each series is standardized against the placebos of its own country (z-score);
placebo z-scores (leave-one-out) are pooled across countries into a null of 251 values; one-sided
empirical p-values; Benjamini–Hochberg correction separately for relationship topics (170) and
controls (128).

**Positive-control check before the gate** (B4). Climate and calendar controls must beat the
null (> 50% of series), climate controls must flip between hemispheres (≥ 18 weeks apart) and
calendar controls must not (≤ 8 weeks).

**Amendment** Under the registered statistic (F_s), only 21% of climate and 33%
of calendar controls beat the null. Diagnosed on controls and placebos only: placebos have a
small but very regular holiday dip, and F_s measures regularity, not size. The user changed the
primary statistic to the **seasonal amplitude plus a noise guard** (does the annual pattern line
up across the 5 years?), before any relationship result was viewed. The F_s test stays as a
secondary analysis. Text: [preregistration.md](preregistration.md) section C2.

**Outcome**

| Check | Result |
|---|---|
| C1 climate controls beat the null | 85% of 82 series → pass |
| C2 calendar controls beat the null | 67% of 46 → pass |
| C3 climate controls flip | 6 of 6 (21–26 weeks apart) → pass |
| C4 calendar controls do not flip | 3 of 3 (≤ 2 weeks apart) → pass |
| **Gate 1** | **0 of 170** relationship series significant; formation 0 of 14, dissolution 0 of 14 countries → **FAIL** |
| Same under | placebo null without dictionary/calculator (S1), without TR and JP (S2), the original F_s test, and a post-hoc parametric test without the 1/252 p-value floor|

Following the pre-registered rule (FAIL → write up the null result), the user decided not to
start the later phases.

| Reproduce | Output |
|---|---|
| `uv run cuffing analyze-seasonality` (about 80 min with the bootstrap) | `seasonality`, `seasonal_profile`, `stl_components` tables in DuckDB |
| `uv run cuffing check-controls` | C1–C4 on screen |
| `uv run cuffing report-phase2` | [results/phase_2_tables.md](../results/phase_2_tables.md) (control checks, Gate 1 under every variant, summary by family, all 170 relationship series, circular statistics, formation vs dissolution) and `results/figures/phase2_*.png` |

## Step 4 — Post hoc: seasonal shape beyond the generic rhythm (22 Oct)

After Gate 1, the user asked whether relationship topics differ in *shape* from everyday
searches even though their swing is no larger. Plan fixed before computing:
[preregistration.md](preregistration.md) 3.1.

**Method.** Subtract each country's mean placebo profile from every profile (leave-one-out for
placebos) and test the amplitude of what remains, with the same null, noise guard,
Benjamini–Hochberg families and 60%-of-countries rule as Gate 1; control check first.

**Outcome** Control check passes (90% climate, 70% calendar controls). Formation shows
an excess shape in 3 of 14 countries, dissolution in 1 of 14 → **no shape difference** under the
pre-specified rule. Two corrections were made before interpreting (leave-one-out profiles for
placebos; wording of the school-break share).

| Reproduce | Output |
|---|---|
| `uv run cuffing analyze-excess` | [results/exploratory_excess_tables.md](../results/exploratory_excess_tables.md) and `results/figures/exploratory_holiday_share.png` |

## Step 5 — Post hoc: robustness of the null result (22 Oct)

The user asked whether the null result could be an artefact of the method. Four checks
were defined before running, a fifth (B2) after seeing B and before running it:
[preregistration.md](preregistration.md) 3.2.

| Check | What it does | Outcome |
|---|---|---|
| A Sensitivity | Adds a winter-peaking cycle of known size to every relationship series and reruns the primary test | Peak-to-trough 1.5× (±20%): detected in 0% of series; 1.86× (±30%): 39%, Gate 1 would pass; 3×: 95% |
| B Pooled family test | Mean amplitude of each family vs placebos, within country | Formation 1.29× placebos (p = 0.0001), dissolution 1.06× (p = 0.16) |
| B2 Noise-corrected amplitude | B after subtracting the amplitude expected from noise alone | Formation 0.062, dissolution 0.030, placebos 0.105 (log scale): the excess in B is noise |
| C Household placebos | Primary test with only household placebos as the null | Same placebo swing (1.43); 0 of 170 significant |
| D Event weeks | Event week vs weeks ±2…±5, relative to placebos; sign test across countries | New Year week 14 of 14 countries, Christmas 12 of 14, Valentine's Day 8 of 13 (not significant overall) |

| Reproduce | Output |
|---|---|
| `uv run cuffing robustness` | [results/robustness_tables.md](../results/robustness_tables.md) |

The figures of the write-up (figures 1–8, drawn from the outputs of steps 3–5) are generated
by `uv run cuffing paper-figures` into [results/figures/paper/](../results/figures/paper/).

## Step 6 — Supplementary: the topic "sex" (10 Nov, not pre-registered)

At the user's request, the methods of steps 3–5 were applied to one more topic, the Knowledge
Graph entity "Human sexual activity" (`/m/08_4ns`). This step is post hoc and was **not
planned before computing**: the topic was chosen after the main results were known, and the
analysis was first run in a separate folder outside the repository the same day, then added here.

- **Entity.** Resolved with the top-topics method in the 11 languages as in step 2. No entity
  met the automatic rule; "Human sexual activity" was the only sex-related entity recurring
  across languages (top in DE and PL, second in NL and GB, present in TR) and was chosen by hand.
- **Data.** One pull per country for the frozen window (14 requests). It is configured in
  `settings.yaml` (`supplementary`), not in `topics.yaml`, and stored without a pull-plan entry,
  so the Phase 1 and Phase 2 results are unchanged. The design allows one pull per day up to 5,
  as in step 2; so far 1 pull per country.
- **Tests.** As in step 3 against the stored placebo results (Benjamini–Hochberg over the 14
  countries of this topic); excess shape as in step 4; event weeks as in check D of step 5.
- **One-off burst.** The data show a simultaneous burst from late January to February 2022 in
  10 of 14 countries (up to 27 times the usual level), found on inspection. The event-week
  comparison is therefore also reported without event instances overlapping it.

**Outcome**

| Analysis | Result |
|---|---|
| Primary test, Gate-1-style rule | 0 of 14 countries → FAIL (also parametric p and F_s) |
| Excess shape | 1 of 14 (AR) → no shape difference |
| Median peak-to-trough ratio | 1.83 (placebos 1.43, formation 1.54) |
| Christmas week vs placebos | higher in 13 of 14 countries (14.5% without the burst) |
| Valentine's Day week | higher in 12 of 13 (11 of 13, +8.6%, without the burst) |
| New Year week | higher in 12 of 14 (11 of 14, +3.8%, without the burst) |

| Reproduce | Output |
|---|---|
| `uv run cuffing supplementary-pull` (needs an API key; one pull per day) | stored in DuckDB `raw_pulls` |
| `uv run cuffing supplementary` | [results/supplementary_sex_tables.md](../results/supplementary_sex_tables.md) and `results/figures/supplementary_sex_*.png` |

## Step 7 — Comparison with earlier studies (exploratory)

To relate the results to the two closest Google Trends studies, their methods were applied to
our data afterwards ([methods.md](methods.md) section 11). Not pre-registered.

- **Markey and Markey (2013)** fitted a 6-month cycle to monthly US searches for sex and dating
  sites and found one (R² 0.16–0.24) but not in their control keywords (0.01–0.04). With their
  method, US dating-app searches show the same cycle (peaks January and July, amplitude 5%,
  R² 0.16), but so do 8 of 18 US everyday searches (median R² 0.136, against 0.066 for formation
  topics).
- **Wood et al. (2017)** found sex searches dropping during Ramadan and peaking at Eid in Muslim
  countries. In Turkey, Egypt and Indonesia, searches for sex fall by 26–29% during Ramadan while
  everyday searches barely move; the Eid rise relative to everyday searches comes mostly from
  everyday searches falling by 9–23% in the Eid week.

| Reproduce | Output |
|---|---|
| `uv run cuffing literature-checks` | [results/literature_checks_tables.md](../results/literature_checks_tables.md) |

## Reproducing everything

```sh
uv sync
uv run pytest                          # 87 tests, no data needed
just phase1                            # data collection: needs an API key (.env.example)
just phase2                            # step 3
just posthoc                           # steps 4 and 5, and the publication figures
uv run cuffing supplementary           # step 6
uv run cuffing literature-checks       # step 7
```

The data are not included (see the README). With the original database, steps 3–7 reproduce
the committed files in `results/` exactly; all random procedures use the seed 20261022. New
pulls give slightly different values, because the API samples and normalizes per request.