# Quantitative Analysis of Seasonality in Romantic Relationships

Does romantic relationships follow a seasonal pattern and what are the effecting factors causing this pattern and how influential they are? As terms such as “cuffing season” and “fielding season”  became a part of the daily vocabulary assumed seasonal behaviors are topic of question in terms of their rationality.

This repository contains the code and records of a pre-registered analysis of Google Trends data in 14 countries. It tests whether search trends in **forming** relationships and **ending** them follows a seasonal cycle, as the "cuffing season" idea suggests, and whether such a cycle would follow the climate or the cultural calendar.

## Findings Summary

1. No seasonal cycle beyond the annual rhythm of everyday searches is detected in relationship formation and dissolution topics
   in any of the 14 countries: 0 of 170 series, under every pre-registered and sensitivity variant. 
2. Test ran on known seasonal topics (ice cream, sunscreen, Christmas trees, etc… ) passes, showing the validity of the method.
   As there are visible trends on corresponding seasons and climate specific topics flip in between hemispheres.
3. As the Trends API reports shares of all searches, everyday search behavior is not flat; it follows an annual rhythm 
   (median peak-to-trough 1.43) where it dips around the holidays.
4. Where search topics have a peak at all, the peak is around the end of the year in both hemispheres, showing calender based trend
   rather climate based.
5. Search rhythms for formation and dissolution topics move together.
6. The design would detect a cycle of about ±30% beyond everyday searches, not ±20%; after
   removing noise, relationship topics swing less than everyday searches. 
7. Short calendar events do stand out: the New Year week in all 14 countries and Christmas in 12;
   Valentine's Day only in Western countries.
8. Searches for sex show the same absence of a cycle, but stronger and more widespread holiday
   weeks, including Valentine's Day in non-Western countries.

## Results and where they come from

| Result | Output | Command |
|---|---|---|
| 563 of 616 country × topic series usable (Gate 1a: PASS) | [results/phase_1_tables.md](results/phase_1_tables.md) | `cuffing report-phase1` |
| Positive controls pass: climate and calendar controls beat the placebo null; climate controls flip between hemispheres, calendar controls do not | [results/phase_2_tables.md](results/phase_2_tables.md) | `cuffing report-phase2` |
| 0 of 170 relationship series seasonal beyond everyday searches (Gate 1: FAIL), under every pre-registered and sensitivity variant | [results/phase_2_tables.md](results/phase_2_tables.md) | `cuffing report-phase2` |
| No relationship-specific seasonal shape after removing the everyday-search rhythm (post hoc) | [results/exploratory_excess_tables.md](results/exploratory_excess_tables.md) | `cuffing analyze-excess` |
| Detectable effect size, noise-corrected amplitude, alternative placebos, event weeks (post hoc) | [results/robustness_tables.md](results/robustness_tables.md) | `cuffing robustness` |
| Figures 1–8 of the write-up | [results/figures/paper/](results/figures/paper/) | `cuffing paper-figures` |
| Supplementary, not pre-registered: the topic "sex" with the same methods (no seasonal cycle; strong Christmas, Valentine's Day and New Year weeks) | [results/supplementary_sex_tables.md](results/supplementary_sex_tables.md) | `cuffing supplementary` |
| Exploratory: the methods of Markey and Markey (2013) and Wood et al. (2017) applied to our data (their 6-month cycle also appears in everyday searches; searches for sex fall 26–29% during Ramadan) | [results/literature_checks_tables.md](results/literature_checks_tables.md) | `cuffing literature-checks` |

## The process

1. **[docs/process.md](docs/process.md)**: the process step by step (what was done, the rule
   that decided each next step, the outcome, the command and the output). Start here.
2. **[docs/preregistration.md](docs/preregistration.md)**: every analysis plan, verbatim, as it
   was before the analysis it governs was run, with the time it was fixed.
3. **[docs/methods.md](docs/methods.md)**: every method in detail (definitions, formulas,
   parameters, seeds), including what "seasonal cycle" means here.
4. **[docs/sources.md](docs/sources.md)**: provenance of every external value in `config/`.
5. **[docs/findings.md](docs/findings.md)**: findings based on the analysis.

The analysis was planned by the author and run with Claude Code (Opus 5.5) under the author's direction. Technical documentation is prepared by AI agent based on repository history and reviewed and edited by the author. Findings based on the results of executed quantitative analysis and literature research giving in **[docs/findings.md](docs/findings.md)** is done by the author, edited by AI.

## Reproducing

Requires Python 3.11 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run cuffing validate-config
uv run pytest                        # 87 tests, no data needed
```

The data are not included (see below). With the database (`data/processed/cuffing.duckdb`) in
place, the results are regenerated with:

```sh
uv run cuffing report-phase1         # results/phase_1_tables.md
uv run cuffing analyze-seasonality   # Phase 2 metrics and tests (about 80 min with bootstrap)
uv run cuffing report-phase2         # results/phase_2_tables.md and figures
uv run cuffing analyze-excess        # post hoc: seasonal shape
uv run cuffing robustness            # post hoc: robustness checks
uv run cuffing paper-figures         # figures 1-8 -> results/figures/paper/
uv run cuffing supplementary         # supplementary topic (pulled with supplementary-pull)
uv run cuffing literature-checks     # comparison with earlier studies
```

All random procedures use a fixed seed, so these reproduce the files in `results/`.
Collecting the data again requires a Google Trends Research API key (copy
[.env.example](.env.example) to `.env` and fill it in) and the Phase 1 steps in the
[justfile](justfile). New pulls give slightly different values, because the API samples and
normalizes per request.

## Layout

```
config/          countries, topics (entity IDs, keywords), events and calendars, settings
src/cuffing/
  ingest/        Trends API client, topic resolution, pull planner, aggregation, quality,
                 covariates (Phase 1)
  analysis/      seasonality metrics, placebo null, circular statistics (Phase 2);
                 shape and robustness checks (post hoc)
  reporting/     generated tables and figures
  db/            DuckDB schema (raw API responses are stored append-only)
tests/           pytest
results/         generated tables and figures (do not edit; regenerate with the commands above)
docs/            process, methods, pre-registration, data sources
```

## Data availability

Raw API responses, the weekly series and the DuckDB database are not in this repository
(`data/` is gitignored), and neither is the development history. Every statistic used in the
write-up is in the generated tables in [results/](results/).

## License

[MIT](LICENSE).
