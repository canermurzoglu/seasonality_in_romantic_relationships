from __future__ import annotations

import datetime as dt

import yaml

from cuffing.cli import main


def test_validate_config_ok(capsys):
    assert main(["validate-config"]) == 0
    assert "Config OK" in capsys.readouterr().out


def test_validate_config_invalid(edit_yaml, capsys):
    def break_it(d):
        d["repeat_pulls"] = 0

    config_dir = edit_yaml("settings.yaml", break_it)
    assert main(["--config-dir", str(config_dir), "validate-config"]) == 1
    assert "INVALID" in capsys.readouterr().out


def test_init_db(tmp_path, capsys):
    db = tmp_path / "x.duckdb"
    assert main(["init-db", "--db", str(db)]) == 0
    assert db.exists()


def test_freeze_window_keeps_comments_and_refuses_refreeze(config_copy):
    args = ["--config-dir", str(config_copy), "freeze-window"]
    assert main([*args, "--date", "2026-10-17"]) == 1  # already frozen
    assert main([*args, "--date", "2026-10-17", "--force"]) == 0
    text = (config_copy / "settings.yaml").read_text(encoding="utf-8")
    assert "# Google Trends weeks run Sunday-Saturday" in text
    assert yaml.safe_load(text)["window"]["end"] == dt.date(2026, 10, 17)
    assert main([*args, "--date", "2026-10-24"]) == 1
