"""Topic resolution: keyword queries → Knowledge Graph entity (MID) per topic.

For each enabled topic and keyword language, getTopTopics is called in the language's
representative country with the first keyword. Per language the chosen candidate is the
highest-ranked one whose title matches the topic label (else the top candidate). A topic is
`auto` when the most common chosen MID matches the label and agrees across at least
`min_languages_agree` languages; otherwise `ambiguous` (manual review) or `unresolved`
(keyword mode).
"""

from __future__ import annotations

import difflib
import json
import re
from collections import Counter
from pathlib import Path

import duckdb
import pandas as pd

from cuffing.config.models import MID_NONE, MID_RE, ProjectConfig

TOP_K = 5
SUMMARY_COLUMNS = [
    "topic_id",
    "family",
    "label",
    "status",
    "best_mid",
    "best_title",
    "similarity",
    "n_languages",
    "n_agree",
    "alternatives",
    "decision",
    "notes",
]


def normalize(s: str) -> str:
    s = re.sub(r"\(.*?\)", " ", s.lower())
    return " ".join(re.findall(r"[0-9a-z]+", s))


def title_similarity(title: str, label: str) -> float:
    """1.0 when the title contains every label word, else difflib ratio of normalized text.

    Only this direction counts: a broader title ("Google" for "Google Translate") is not a match.
    """
    a, b = normalize(title), normalize(label)
    if not a or not b:
        return 0.0
    ta, tb = set(a.split()), set(b.split())
    if tb <= ta:  # the title contains every word of the label ("Online dating service")
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def candidates_frame(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> pd.DataFrame:
    """All stored topTopics candidates for the resolution plan, one row per candidate."""
    labels = {t.id: t.label for t in cfg.topics.topics}
    rows = con.execute(
        "SELECT p.topic_ids[1], p.country, p.terms[1], p.params, r.payload "
        "FROM pull_plan p JOIN raw_pulls r USING (request_hash) WHERE p.purpose = 'resolution'"
    ).fetchall()
    out = []
    for topic_id, geo, query, params, payload in rows:
        lang = json.loads(params).get("lang")
        items = (json.loads(payload) or {}).get("item", [])
        if not items:
            out.append([topic_id, lang, geo, query, None, None, None, None, 0.0])
        for rank, it in enumerate(items):
            sim = title_similarity(it.get("title", ""), labels[topic_id])
            out.append(
                [
                    topic_id,
                    lang,
                    geo,
                    query,
                    rank,
                    it.get("title"),
                    it.get("mid"),
                    it.get("value"),
                    sim,
                ]
            )
    cols = ["topic_id", "lang", "geo", "query", "rank", "title", "mid", "value", "similarity"]
    return pd.DataFrame(out, columns=cols)


def summarize(cands: pd.DataFrame, cfg: ProjectConfig) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Mark the chosen candidate per language and classify each topic."""
    res = cfg.settings.resolution
    cands = cands.copy()
    cands["chosen"] = False
    summary = []
    for topic in cfg.topics.enabled():
        sub = cands[(cands.topic_id == topic.id) & cands.mid.notna()]
        chosen: dict[str, tuple[str, str, float]] = {}
        for lang, g in sub.groupby("lang"):
            g = g.sort_values("rank").head(TOP_K)
            match = g[g.similarity >= res.min_title_similarity]
            pick = match.iloc[0] if len(match) else g.iloc[0]
            cands.loc[pick.name, "chosen"] = True
            chosen[lang] = (pick.mid, pick.title, pick.similarity)
        n_langs = cands[cands.topic_id == topic.id].lang.nunique()
        if not chosen:
            summary.append(
                _row(topic, "unresolved", None, None, 0.0, n_langs, 0, "", "no candidates")
            )
            continue
        counts = Counter(m for m, _, s in chosen.values() if s >= res.min_title_similarity)
        if not counts:
            counts = Counter(m for m, _, _ in chosen.values())
        best_mid, n_agree = counts.most_common(1)[0]
        best_title, best_sim = next((t, s) for m, t, s in chosen.values() if m == best_mid)
        alternatives = "; ".join(
            f"{m} {next(t for mm, t, _ in chosen.values() if mm == m)!r} x{n}"
            for m, n in Counter(m for m, _, _ in chosen.values()).most_common()
            if m != best_mid
        )
        if best_sim >= res.min_title_similarity and n_agree >= res.min_languages_agree:
            status = "auto"
        else:
            status = "ambiguous"
        summary.append(
            _row(topic, status, best_mid, best_title, best_sim, n_langs, n_agree, alternatives, "")
        )
    return cands, pd.DataFrame(summary, columns=SUMMARY_COLUMNS)


def _row(topic, status, mid, title, sim, n_langs, n_agree, alternatives, notes):
    return [
        topic.id,
        topic.family,
        topic.label,
        status,
        mid,
        title,
        round(float(sim), 3),
        n_langs,
        n_agree,
        alternatives,
        "",
        notes,
    ]


def decisions_from_summary(summary: pd.DataFrame) -> tuple[dict[str, str], list[str]]:
    """Map topic_id → entity_mid from the reviewed summary. Returns (decisions, problems).

    `decision` column: empty (accept auto), `accept`, a MID (/m/... or /g/...), or `keyword`.
    Ambiguous or unresolved topics need an explicit decision.
    """
    decisions, problems = {}, []
    for r in summary.fillna("").itertuples(index=False):
        d = str(r.decision).strip()
        if d in ("", "accept"):
            if r.status == "auto" or (d == "accept" and r.best_mid):
                decisions[r.topic_id] = r.best_mid
            else:
                problems.append(f"{r.topic_id}: status {r.status} needs a decision")
        elif d == "keyword":
            decisions[r.topic_id] = MID_NONE
        elif MID_RE.match(d):
            decisions[r.topic_id] = d
        else:
            problems.append(f"{r.topic_id}: unrecognised decision {d!r}")
    return decisions, problems


def write_mids(topics_yaml: Path, decisions: dict[str, str]) -> list[tuple[str, str, str]]:
    """Set entity_mid per topic in topics.yaml in place (comments preserved).

    Returns (topic_id, old, new) for every changed topic.
    """
    text = topics_yaml.read_text(encoding="utf-8")
    changes = []
    for topic_id, mid in decisions.items():
        pattern = re.compile(
            rf"(^  - id: {re.escape(topic_id)}\n"
            r"(?:    (?!entity_mid:).*\n)*?    entity_mid: )(\S+)",
            re.MULTILINE,
        )
        m = pattern.search(text)
        if not m:
            raise ValueError(f"entity_mid line for topic {topic_id} not found in {topics_yaml}")
        if m.group(2) != mid:
            changes.append((topic_id, m.group(2), mid))
            text = text[: m.start(2)] + mid + text[m.end(2) :]
    topics_yaml.write_text(text, encoding="utf-8", newline="\n")
    return changes
