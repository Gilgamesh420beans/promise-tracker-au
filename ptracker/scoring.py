"""Source reliability score (spec: 'Source reliability score').

    R = 0.30 T + 0.20 I + 0.15 H + 0.15 C + 0.10 X + 0.10 F

The score rates a piece of evidence *for a specific promise*, so the
conflict-of-interest factor depends on the promise's topics and party.
Weights are versioned: changing them must bump METHOD_VERSION and rescore.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from .models import Independence, Source, SourceKind

METHOD_VERSION = "1.0.0"

WEIGHTS = {"T": 0.30, "I": 0.20, "H": 0.15, "C": 0.15, "X": 0.10, "F": 0.10}

TYPE_SCORES = {
    SourceKind.LEGISLATION: 100,
    SourceKind.OFFICIAL_DATA: 100,
    SourceKind.AUDIT: 95,
    SourceKind.PEER_REVIEWED: 90,
    SourceKind.INTL_EVALUATION: 90,
    SourceKind.ANALYSIS: 75,
    SourceKind.NEWS: 70,
    SourceKind.MINISTERIAL_RELEASE: 70,   # a primary record of what govt says; independence is penalised separately
    SourceKind.INDUSTRY: 55,
    SourceKind.OPINION: 35,
    SourceKind.PARTY: 30,
    SourceKind.SOCIAL: 10,
}

INDEPENDENCE_SCORES = {
    Independence.INDEPENDENT: 100,
    Independence.STATISTICAL_AGENCY: 85,
    Independence.MINISTER: 40,
    Independence.PARTY: 20,
}

# Primary/official records have no per-author correction history; use a fixed track-record score.
OFFICIAL_KINDS = {SourceKind.LEGISLATION, SourceKind.OFFICIAL_DATA, SourceKind.AUDIT,
                  SourceKind.INTL_EVALUATION, SourceKind.MINISTERIAL_RELEASE}

BANDS = [(85, "Very high"), (70, "High"), (50, "Moderate"), (30, "Low"), (0, "Very low")]

COMMERCIAL_CONFLICT_PENALTY = 30
DONATION_CONFLICT_PENALTY = 20
DONATION_LOOKBACK_YEARS = 4
UNREVIEWED_TRACK_RECORD_CAP = 70.0


@dataclass
class ScoringContext:
    """What we know about the promise the source is being used for."""
    promise_topics: list[str] = field(default_factory=list)
    promise_party_id: str | None = None
    independent_corroborations: int = 0       # other independent sources agreeing
    contradicted_by_primary: bool = False
    outlet_donations: list[dict] = field(default_factory=list)  # [{party_id, financial_year}]
    today: dt.date = field(default_factory=dt.date.today)


def band(score: float) -> str:
    for floor, name in BANDS:
        if score >= floor:
            return name
    return "Very low"


def _track_record(src: Source) -> float:
    if src.kind in OFFICIAL_KINDS:
        return 95.0
    score = 100.0
    for holder in (src.outlet, src.author):
        if holder is None:
            continue
        score -= 5 * (holder.corrections_3y or 0)
        score -= 15 * (holder.findings_upheld_3y or 0)
        score -= 10 * (holder.factcheck_negative_3y or 0)
    if src.outlet is None and src.author is None:
        # No outlet/author record on file: unknown is not the same as clean
        if src.kind in {SourceKind.NEWS, SourceKind.OPINION, SourceKind.SOCIAL}:
            score = 50.0
        elif src.kind == SourceKind.PEER_REVIEWED:
            score = 90.0
        else:
            score = UNREVIEWED_TRACK_RECORD_CAP
    elif src.outlet is not None and not src.outlet.track_record_reviewed:
        score = min(score, UNREVIEWED_TRACK_RECORD_CAP)
    return max(0.0, min(100.0, score))


def _corroboration(ctx: ScoringContext) -> float:
    if ctx.contradicted_by_primary:
        return 0.0
    n = ctx.independent_corroborations
    return 20.0 if n <= 0 else 60.0 if n == 1 else 100.0


def _transparency(src: Source) -> float:
    checks = [src.has_named_author or src.kind in OFFICIAL_KINDS, src.has_date,
              src.links_to_data, src.method_explained]
    return 25.0 * sum(bool(c) for c in checks)


def _fy_start_year(fy: str) -> int:
    return int(fy.split("-")[0])


def conflict_flags(src: Source, ctx: ScoringContext) -> list[dict]:
    """Transparency flags shown next to the score (never hidden inside it)."""
    flags: list[dict] = []
    outlet = src.outlet
    if outlet is None:
        return flags
    published = src.published_at or ctx.today
    topics = {t.lower() for t in ctx.promise_topics}
    for interest in outlet.commercial_interests or []:
        start = dt.date.fromisoformat(interest["from"]) if interest.get("from") else dt.date.min
        end = dt.date.fromisoformat(interest["to"]) if interest.get("to") else dt.date.max
        if not (start <= published <= end):
            continue
        if topics & {t.lower() for t in interest.get("topics", [])}:
            flags.append({"type": "commercial_interest", "label": interest.get("flag", "Commercial interest"),
                          "detail": interest["description"], "source_url": interest.get("source_url")})
    if ctx.promise_party_id:
        cutoff = ctx.today.year - DONATION_LOOKBACK_YEARS
        hits = [d for d in ctx.outlet_donations
                if d["party_id"] == ctx.promise_party_id and _fy_start_year(d["financial_year"]) >= cutoff]
        if hits:
            flags.append({"type": "donation", "label": "Owner donated to this party",
                          "detail": f"{len(hits)} disclosed donation(s) in the last {DONATION_LOOKBACK_YEARS} years"})
    return flags


def score_source(src: Source, ctx: ScoringContext) -> tuple[float, dict, list[dict]]:
    flags = conflict_flags(src, ctx)
    conflict = 100.0
    if any(f["type"] == "commercial_interest" for f in flags):
        conflict -= COMMERCIAL_CONFLICT_PENALTY
    if any(f["type"] == "donation" for f in flags):
        conflict -= DONATION_CONFLICT_PENALTY

    factors = {
        "T": float(TYPE_SCORES[src.kind]),
        "I": float(INDEPENDENCE_SCORES[src.independence]),
        "H": _track_record(src),
        "C": _corroboration(ctx),
        "X": _transparency(src),
        "F": max(0.0, conflict),
    }
    total = round(sum(WEIGHTS[k] * v for k, v in factors.items()), 1)
    if src.score_override is not None:
        total = src.score_override
    breakdown = {"factors": factors, "weights": WEIGHTS, "total": total, "band": band(total),
                 "method_version": METHOD_VERSION,
                 "override_reason": src.override_reason if src.score_override is not None else None}
    return total, breakdown, flags


def promise_confidence(scores: list[float]) -> float | None:
    """Average of the evidence attached to the current status."""
    return round(sum(scores) / len(scores), 1) if scores else None
