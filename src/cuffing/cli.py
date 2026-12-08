"""Command-line entry point: `cuffing <command>`."""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from collections import Counter
from pathlib import Path

from cuffing.config.loader import ConfigError, load_config
from cuffing.config.models import FAMILIES
from cuffing.db.connection import init_db
from cuffing.paths import config_dir as default_config_dir
from cuffing.paths import resolve


def cmd_validate_config(args: argparse.Namespace) -> int:
    try:
        cfg, warnings = load_config(args.config_dir)
    except ConfigError as exc:
        print(f"Config INVALID ({len(exc.errors)} errors):")
        for e in exc.errors:
            print(f"  ERROR {e}")
        return 1

    start, end = cfg.settings.window.resolve()
    enabled = Counter(t.family for t in cfg.topics.enabled())
    disabled = Counter(t.family for t in cfg.topics.topics if not t.enabled)
    print(f"Config OK ({args.config_dir or default_config_dir()})")
    print(
        f"  window: {start} .. {end} ({cfg.settings.window.n_weeks} weeks, "
        f"{'frozen' if cfg.settings.window.end else 'rolling'})"
    )
    print(
        f"  countries: {len(cfg.countries.countries)} "
        f"({', '.join(c.iso2 for c in cfg.countries.countries)})"
    )
    print(f"  languages: {', '.join(sorted(cfg.countries.languages()))}")
    print("  topics (enabled/disabled):")
    for fam in FAMILIES:
        if enabled[fam] or disabled[fam]:
            print(f"    {fam:<17} {enabled[fam]:>3} / {disabled[fam]}")
    print(f"  events: {len(cfg.events.events)}")
    print(f"  backends: {' > '.join(cfg.settings.backend_order)}")
    for w in warnings:
        print(f"  WARN  {w}")
    return 0


def cmd_init_db(args: argparse.Namespace) -> int:
    cfg, _ = load_config(args.config_dir)
    db_path = Path(args.db) if args.db else resolve(cfg.settings.paths.duckdb)
    tables = init_db(db_path)
    print(f"DuckDB ready at {db_path}: {', '.join(tables)}")
    return 0


WINDOW_END_RE = re.compile(r"^(?P<indent>[ \t]+)end:[^\n#]*(?P<comment>#.*)?$", re.MULTILINE)


def cmd_freeze_window(args: argparse.Namespace) -> int:
    """Write a fixed window end date into settings.yaml, keeping comments intact."""
    cfg, _ = load_config(args.config_dir)
    if cfg.settings.window.end and not args.force:
        print(f"window.end already frozen at {cfg.settings.window.end}; use --force to change")
        return 1
    end = args.date or dt.date.today()
    path = Path(args.config_dir or default_config_dir()) / "settings.yaml"
    text = path.read_text(encoding="utf-8")
    matches = list(WINDOW_END_RE.finditer(text))
    if len(matches) != 1:
        print(f"expected exactly one indented 'end:' key in {path}, found {len(matches)}")
        return 1
    m = matches[0]
    comment = f"  {m['comment']}" if m["comment"] else ""
    new_line = f"{m['indent']}end: {end.isoformat()}{comment}"
    path.write_text(text[: m.start()] + new_line + text[m.end() :], encoding="utf-8", newline="\n")
    start, last = cfg.settings.window.model_copy(update={"end": end}).resolve()
    print(f"window frozen: end={end} -> weeks {start} .. {last}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cuffing", description=__doc__)
    parser.add_argument("--config-dir", type=Path, default=None, help="default: <root>/config")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("validate-config", help="validate all config files").set_defaults(
        func=cmd_validate_config
    )

    p = sub.add_parser("init-db", help="create the DuckDB schema (idempotent)")
    p.add_argument("--db", default=None, help="default: settings.paths.duckdb")
    p.set_defaults(func=cmd_init_db)

    p = sub.add_parser("freeze-window", help="fix window.end so pulls are reproducible")
    p.add_argument("--date", type=dt.date.fromisoformat, default=None, help="default: today")
    p.add_argument("--force", action="store_true", help="overwrite an existing frozen end")
    p.set_defaults(func=cmd_freeze_window)

    from cuffing import cli_analysis, cli_ancillary, cli_ingest

    cli_ingest.register(sub)
    cli_ancillary.register(sub)
    cli_analysis.register(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
