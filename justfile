# Task runner. Install just with `uv tool install rust-just`; every recipe is a thin wrapper,
# so the commands also work when typed directly.

set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

default:
    @just --list

setup:
    uv sync

lint:
    uv run ruff check .
    uv run ruff format --check .

fmt:
    uv run ruff format .
    uv run ruff check --fix .

test:
    uv run pytest

validate:
    uv run cuffing validate-config

init-db:
    uv run cuffing init-db

# Phase 0: scaffold checks
phase0: validate init-db test lint

# Phase 1: topic resolution and data acquisition (needs GOOGLE_TRENDS_API_KEY in .env).
# Resolution needs a manual review step (data/interim/topic_resolution_summary.csv, then
# `cuffing apply-resolution`) before pulling.
resolve:
    uv run cuffing resolve-topics

# Resumable; rerun daily until the repeat test (and the repeats it triggers) are done
pull:
    uv run cuffing pull --with-repeats

ancillary:
    uv run cuffing build-geography
    uv run cuffing fetch-climate
    uv run cuffing build-daylight
    uv run cuffing build-calendars

phase1: pull ancillary
    uv run cuffing aggregate
    uv run cuffing quality
    uv run cuffing report-phase1

# Phase 2: signal vs noise (Gate 1); the bootstrap takes about 80 minutes
phase2:
    uv run cuffing analyze-seasonality
    uv run cuffing check-controls
    uv run cuffing report-phase2

# Post-hoc analyses of the null result and the publication figures
posthoc:
    uv run cuffing analyze-excess
    uv run cuffing robustness
    uv run cuffing paper-figures

# Supplementary topic (not pre-registered): pull once per day, then analyse
supplementary:
    uv run cuffing supplementary-pull
    uv run cuffing supplementary

# Comparison with Markey & Markey (2013) and Wood et al. (2017) (exploratory)
literature:
    uv run cuffing literature-checks
