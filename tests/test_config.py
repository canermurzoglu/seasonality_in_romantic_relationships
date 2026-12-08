from __future__ import annotations

import datetime as dt

import pytest

from cuffing.config.loader import ConfigError, load_config
from cuffing.config.models import MIN_PLACEBOS, Window


def _errors(config_dir) -> str:
    with pytest.raises(ConfigError) as exc:
        load_config(config_dir)
    return "\n".join(exc.value.errors)


def test_repo_config_is_valid():
    cfg, _ = load_config()
    assert len(cfg.countries.countries) == 14
    assert len(cfg.topics.enabled("placebo")) >= MIN_PLACEBOS
    assert cfg.settings.repeat_pulls == 5
    assert len(cfg.topics.enabled()) == 44


def test_hemisphere_must_match_latitude(edit_yaml):
    def flip(d):
        d["countries"][0]["hemisphere"] = "S"

    assert "contradicts lat" in _errors(edit_yaml("countries.yaml", flip))


def test_unknown_anchor_rejected(edit_yaml):
    def set_anchor(d):
        d["anchor_topic"] = "does_not_exist"

    assert "anchor_topic" in _errors(edit_yaml("settings.yaml", set_anchor))


def test_too_few_placebos_rejected(edit_yaml):
    def disable(d):
        placebos = [t for t in d["topics"] if t["family"] == "placebo"]
        for t in placebos[: len(placebos) - MIN_PLACEBOS + 1]:
            t["enabled"] = False

    assert "placebo" in _errors(edit_yaml("topics.yaml", disable))


def test_missing_keywords_for_enabled_topic_rejected(edit_yaml):
    def drop_lang(d):
        del d["topics"][0]["keywords"]["ja"]

    assert "lacks keyword fallbacks" in _errors(edit_yaml("topics.yaml", drop_lang))


def test_unknown_event_country_rejected(edit_yaml):
    def add_country(d):
        d["events"][0]["exclude_countries"] = ["XX"]

    assert "unknown countries" in _errors(edit_yaml("events.yaml", add_country))


def test_bad_date_rule_rejected(edit_yaml):
    def bad_rule(d):
        d["events"][0]["rule"] = {"kind": "fixed", "month": 2, "day": 30}

    assert "events.0.rule" in _errors(edit_yaml("events.yaml", bad_rule))


def test_unknown_rule_kind_rejected(edit_yaml):
    def bad_kind(d):
        d["events"][0]["rule"] = {"kind": "solstice"}

    assert "events.0.rule" in _errors(edit_yaml("events.yaml", bad_kind))


def test_google_share_flag_must_match_threshold(edit_yaml):
    def mislabel(d):
        jp = next(c for c in d["countries"] if c["iso2"] == "JP")
        jp["google_share_flag"] = "ok"

    assert "google_share_flag" in _errors(edit_yaml("countries.yaml", mislabel))


def test_extra_fields_rejected(edit_yaml):
    def typo(d):
        d["repeat_pull"] = 3

    assert "repeat_pull" in _errors(edit_yaml("settings.yaml", typo))


@pytest.mark.parametrize(
    ("end", "last"),
    [
        (dt.date(2026, 10, 17), dt.date(2026, 10, 11)),  # Saturday: week Oct 11-17 complete
        (dt.date(2026, 10, 18), dt.date(2026, 10, 11)),  # Sunday: new week just started
        (dt.date(2026, 10, 14), dt.date(2026, 10, 4)),  # Wednesday
    ],
)
def test_window_resolves_to_complete_sunday_weeks(end, last):
    w = Window(years=5, end=end)
    first, got_last = w.resolve()
    assert got_last == last
    assert got_last.weekday() == 6 and first.weekday() == 6
    assert (got_last - first).days // 7 + 1 == 260
