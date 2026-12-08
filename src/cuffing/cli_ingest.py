"""Phase 1 CLI commands: topic resolution, pull planning and execution."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import pandas as pd

from cuffing.config.loader import load_config
from cuffing.db.connection import connect, existing_hashes, init_db
from cuffing.env import load_env
from cuffing.ingest import planner, resolution, runner
from cuffing.ingest.trends_client import select_backend
from cuffing.paths import resolve


def _context(args):
    cfg, _ = load_config(args.config_dir)
    db = resolve(cfg.settings.paths.duckdb)
    init_db(db)
    return cfg, connect(db)


def _interim(cfg) -> Path:
    path = resolve(cfg.settings.paths.data_interim)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _progress(every: int):
    def report(item, summary):
        n = sum(summary.done.values())
        if n % every == 0:
            print(
                f"  ... {n} requests done "
                f"({item.purpose} {item.country} {','.join(item.topic_ids)})"
            )

    return report


def _execute(cfg, con, backend, items, args) -> runner.RunSummary:
    summary = runner.run(
        con,
        backend,
        items,
        weeks=cfg.settings.window.weeks(),
        daily_cap=cfg.settings.backends[backend.name].daily_cap,
        error_log=_interim(cfg) / "pull_errors.jsonl",
        max_requests=args.max_requests,
        progress=_progress(25),
    )
    print(summary)
    return summary


def cmd_resolve_topics(args) -> int:
    cfg, con = _context(args)
    backend = select_backend(cfg.settings, load_env())
    items = planner.resolution_items(cfg, backend)
    planner.save_plan(con, items)
    todo = planner.pending(items, con)
    print(f"resolution: {len(items)} queries, {len(todo)} still to pull (backend {backend.name})")
    if args.dry_run:
        return 0
    summary = _execute(cfg, con, backend, items, args)
    cands, summ = resolution.summarize(resolution.candidates_frame(con, cfg), cfg)
    out = _interim(cfg)
    cands.to_csv(out / "topic_resolution.csv", index=False, encoding="utf-8")
    review = out / "topic_resolution_summary.csv"
    if review.exists():  # keep decisions already entered by the reviewer
        old = pd.read_csv(review, dtype=str).fillna("")
        keep = dict(zip(old.topic_id, old.decision, strict=True))
        summ["decision"] = summ.topic_id.map(keep).fillna("")
    summ.to_csv(review, index=False, encoding="utf-8")
    print(f"wrote {out / 'topic_resolution.csv'} and {review}")
    print(summ.status.value_counts().to_string())
    return 0 if summary.stopped is None else 2


def cmd_apply_resolution(args) -> int:
    cfg, _ = load_config(args.config_dir)
    review = _interim(cfg) / "topic_resolution_summary.csv"
    summ = pd.read_csv(review, dtype=str).fillna("")
    decisions, problems = resolution.decisions_from_summary(summ)
    if problems and not args.partial:
        print("not applied; review needed:")
        for p in problems:
            print(f"  {p}")
        return 1
    topics_yaml = Path(args.config_dir or resolve("config")) / "topics.yaml"
    changes = resolution.write_mids(topics_yaml, decisions)
    for tid, old, new in changes:
        print(f"  {tid}: {old} -> {new}")
    print(f"{len(changes)} topics updated; {len(problems)} left unresolved")
    load_config(args.config_dir)  # re-validate
    return 0


def _series_plan(args):
    cfg, con = _context(args)
    backend = select_backend(cfg.settings, load_env())
    items = planner.series_items(cfg, backend, include_repeats=args.with_repeats)
    planner.save_plan(con, items)
    return cfg, con, backend, items


def cmd_plan_pulls(args) -> int:
    cfg, con, backend, items = _series_plan(args)
    done = existing_hashes(con)
    total = Counter(it.purpose for it in items)
    open_ = Counter(it.purpose for it in items if it.request_hash not in done)
    for purpose in planner.PURPOSE_ORDER:
        if total[purpose]:
            print(f"  {purpose:<16} {total[purpose]:>5} planned, {open_[purpose]:>5} to pull")
    return 0


def cmd_pull(args) -> int:
    cfg, con, backend, items = _series_plan(args)
    if args.purpose:
        items = [it for it in items if it.purpose in args.purpose]
    summary = _execute(cfg, con, backend, items, args)
    return 0 if summary.stopped is None or "budget" in summary.stopped else 2


def register(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("resolve-topics", help="resolve topics to Knowledge Graph MIDs")
    p.add_argument("--dry-run", action="store_true", help="only show the number of queries")
    p.add_argument("--max-requests", type=int, default=None)
    p.set_defaults(func=cmd_resolve_topics)

    p = sub.add_parser("apply-resolution", help="write reviewed MIDs into topics.yaml")
    p.add_argument("--partial", action="store_true", help="apply decided topics, leave others TODO")
    p.set_defaults(func=cmd_apply_resolution)

    for name, func, help_ in (
        ("plan-pulls", cmd_plan_pulls, "build/extend the pull plan and show counts"),
        ("pull", cmd_pull, "execute due plan items (resumable)"),
    ):
        p = sub.add_parser(name, help=help_)
        p.add_argument("--with-repeats", action="store_true", help="include repeats 1..N-1")
        p.add_argument("--max-requests", type=int, default=None)
        p.add_argument("--purpose", nargs="*", choices=planner.PURPOSE_ORDER)
        p.set_defaults(func=func)
