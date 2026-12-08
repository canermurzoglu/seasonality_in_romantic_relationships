"""Phase 1 CLI commands: geography, climate, daylight, calendars, aggregation, quality."""

from __future__ import annotations

import argparse
import datetime as dt
from collections import Counter
from pathlib import Path

import pandas as pd

from cuffing.config.loader import load_config
from cuffing.db.connection import connect, init_db
from cuffing.ingest import aggregate, calendars, climate, daylight, geography, quality
from cuffing.ingest.external_calendars import ExternalCalendars
from cuffing.paths import resolve


def _context(args):
    cfg, _ = load_config(args.config_dir)
    db = resolve(cfg.settings.paths.duckdb)
    init_db(db)
    return cfg, connect(db)


def _replace(con, table: str, df: pd.DataFrame, columns: list[str]) -> None:
    con.execute(f"DELETE FROM {table}")
    con.register("tmp_df", df[columns])
    con.execute(f"INSERT INTO {table} ({', '.join(columns)}) SELECT * FROM tmp_df")
    con.unregister("tmp_df")


def cmd_build_geography(args) -> int:
    cfg, con = _context(args)
    zip_path = geography.download(resolve(cfg.settings.paths.data_external) / "geonames")
    iso2s = list(cfg.countries.by_iso2())
    cities = geography.load_cities(zip_path, iso2s)
    pts = geography.country_points(cities, cfg.settings.climate.n_weather_points)
    cols = ["country", "point_rank", "name", "lat", "lon", "population", "weight", "timezone"]
    _replace(con, "country_geography", pts, cols)
    print(pts[pts.point_rank == 0][["country", "lat", "lon", "population"]].to_string(index=False))
    if not args.no_update_config:
        cents = pts[pts.point_rank == 0].set_index("country")
        coords = {c: (cents.loc[c, "lat"], cents.loc[c, "lon"]) for c in iso2s}
        source = (
            "GeoNames cities15000 population-weighted centroid "
            f"(downloaded {dt.date.fromtimestamp(zip_path.stat().st_mtime)})"
        )
        yaml_path = Path(args.config_dir or resolve("config")) / "countries.yaml"
        for iso2, olat, olon, nlat, nlon in geography.update_countries_yaml(
            yaml_path, coords, source
        ):
            shift = geography.haversine_km(olat, olon, nlat, nlon)
            print(f"  {iso2}: ({olat}, {olon}) -> ({nlat}, {nlon})  moved {shift:.0f} km")
        load_config(args.config_dir)
    return 0


def cmd_fetch_climate(args) -> int:
    cfg, con = _context(args)
    pts = con.execute("SELECT * FROM country_geography WHERE point_rank > 0").df()
    if pts.empty:
        print("run build-geography first")
        return 1
    cache = resolve(cfg.settings.paths.data_raw) / "openmeteo"
    weeks = cfg.settings.window.weeks()
    w_start, w_end = weeks[0], weeks[-1] + dt.timedelta(days=6)
    c_start, c_end = cfg.settings.climate.climatology_start, cfg.settings.climate.climatology_end
    weekly, kp = [], []
    try:
        for c, g in pts.groupby("country"):
            frames = []
            for p in g.itertuples(index=False):
                base = climate.fetch_daily(p.lat, p.lon, c_start, c_end, cache)
                obs = climate.fetch_daily(p.lat, p.lon, w_start, w_end, cache)
                normals = climate.monthly_normals(base)
                k = climate.koppen(normals.temp.tolist(), normals.precip.tolist(), p.lat)
                kp.append([c, p.point_rank, k, p.weight])
                frames.append(
                    (
                        p.weight,
                        climate.weekly_point_weather(obs, climate.doy_climatology(base), weeks),
                    )
                )
            cw = climate.country_weather(frames).reset_index(names="week")
            cw.insert(0, "country", c)
            weekly.append(cw)
            print(f"  {c}: {len(g)} points done")
    except climate.OpenMeteoLimit as exc:
        print(f"Open-Meteo limit reached ({exc}); rerun later, cached points are kept")
        return 2
    wdf = pd.concat(weekly, ignore_index=True)
    _replace(con, "weather_weekly", wdf, ["country", "week", "temp_mean", "precip_sum", "temp_clim",
                                          "precip_clim", "temp_anom", "precip_anom"])  # fmt: skip
    kdf = pd.DataFrame(kp, columns=["country", "point_rank", "koppen", "weight"])
    for r in kdf.itertuples(index=False):
        con.execute(
            "UPDATE country_geography SET koppen = ? WHERE country = ? AND point_rank = ?",
            [r.koppen, r.country, r.point_rank],
        )
    shares = kdf.groupby(["country", "koppen"])["weight"].sum().reset_index()
    out = resolve(cfg.settings.paths.data_interim) / "koppen_population_shares.csv"
    shares.to_csv(out, index=False)
    print(f"weather_weekly: {len(wdf)} rows; Köppen shares -> {out}")
    for c, g in shares.groupby("country"):
        top = g.sort_values("weight", ascending=False).iloc[0]
        configured = cfg.countries.by_iso2()[c].koppen
        mark = "" if top.koppen == configured else f"   <-- config says {configured}"
        desc = ", ".join(
            f"{r.koppen} {r.weight:.0%}"
            for r in g.sort_values("weight", ascending=False).itertuples()
        )
        print(f"  {c}: {desc}{mark}")
    return 0


def cmd_build_daylight(args) -> int:
    cfg, con = _context(args)
    cents = con.execute(
        "SELECT country, lat, lon, timezone FROM country_geography WHERE point_rank = 0"
    ).df()
    if cents.empty:
        print("run build-geography first")
        return 1
    weeks = cfg.settings.window.weeks()
    frames = []
    for r in cents.itertuples(index=False):
        s = daylight.weekly_daylight(r.lat, r.lon, r.timezone, weeks)
        frames.append(
            pd.DataFrame({"country": r.country, "week": s.index, "daylight_hours": s.values})
        )
    df = pd.concat(frames, ignore_index=True)
    _replace(con, "daylight_weekly", df, ["country", "week", "daylight_hours"])
    summary = df.groupby("country").daylight_hours.agg(["min", "max"]).round(1)
    print(summary.to_string())
    return 0


def cmd_build_calendars(args) -> int:
    cfg, con = _context(args)
    ext = ExternalCalendars(resolve(cfg.settings.paths.data_external))
    frame = calendars.weekly_calendar(cfg, cfg.settings.window.weeks(), ext)
    n = calendars.store_calendar(con, frame)
    print(f"calendar_weekly: {n} rows, {frame.variable.nunique()} variables")
    return 0


def cmd_aggregate(args) -> int:
    cfg, con = _context(args)
    factors = aggregate.build_series_agg(con, cfg.settings.anchor_topic)
    out = resolve(cfg.settings.paths.data_interim) / "bridge_factors.csv"
    factors.to_csv(out, index=False)
    n = con.execute("SELECT count(*), count(DISTINCT country || topic) FROM series_agg").fetchone()
    print(f"series_agg: {n[0]} rows, {n[1]} series; bridge factors -> {out}")
    return 0


def cmd_quality(args) -> int:
    cfg, con = _context(args)
    factors_path = resolve(cfg.settings.paths.data_interim) / "bridge_factors.csv"
    factors = pd.read_csv(factors_path) if factors_path.exists() else None
    flags = quality.compute_flags(con, cfg, factors)
    status = quality.series_status(cfg, flags)
    out = resolve(cfg.settings.paths.data_interim) / "series_status.csv"
    status.to_csv(out, index=False)
    diag = quality.diagnose_keyword_entity(con, cfg)
    diag.to_csv(out.with_name("keyword_entity_diagnosis.csv"), index=False)
    print(f"keyword-entity diagnosis: {dict(Counter(diag.diagnosis))}")
    counts = Counter(status.status)
    usable = (counts["green"] + counts["amber"]) / len(status)
    print(f"flags: {len(flags)}; status {dict(counts)}; usable {usable:.1%} -> {out}")
    return 0


def cmd_report_phase1(args) -> int:
    from cuffing.reporting.phase1 import build_tables

    cfg, con = _context(args)
    md = build_tables(con, cfg, resolve(cfg.settings.paths.data_interim))
    out = resolve(cfg.settings.paths.results) / "phase_1_tables.md"
    out.write_text(md, encoding="utf-8", newline="\n")
    print(f"wrote {out}")
    return 0


def register(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("build-geography", help="GeoNames centroids and weather points")
    p.add_argument("--no-update-config", action="store_true", help="do not rewrite countries.yaml")
    p.set_defaults(func=cmd_build_geography)
    for name, func, help_ in (
        ("fetch-climate", cmd_fetch_climate, "Open-Meteo weather, climatology and Köppen classes"),
        ("build-daylight", cmd_build_daylight, "weekly daylight hours at the centroids"),
        ("build-calendars", cmd_build_calendars, "weekly event and holiday variables"),
        ("aggregate", cmd_aggregate, "repeat statistics, anchor rescaling, seasonal index"),
        ("quality", cmd_quality, "quality flags and green/amber/red status"),
        ("report-phase1", cmd_report_phase1, "generate results/phase_1_tables.md"),
    ):
        sub.add_parser(name, help=help_).set_defaults(func=func)
