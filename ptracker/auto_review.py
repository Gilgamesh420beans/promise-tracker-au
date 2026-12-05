"""Automatic review: the rules that stand in for human editors.

The site runs unattended, so every decision an editor would have made is a
written, versioned rule here. The rules are deliberately conservative:
when evidence is weak, nothing changes publicly — the item waits for the
next run, when stronger evidence may have arrived.

Every automatic decision is recorded with approved_by = "automatic rules vX",
and the public site labels those statuses as assessed automatically.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import corrections as corr
from . import models as m
from .status_rules import SHORTFALL_KINDS
from .pipeline import make_proposals, rescore
from .review import approve, reject

RULES_VERSION = "1.0"
AUTHOR = f"automatic rules v{RULES_VERSION}"

# Kinds of source whose link to a promise is trusted at a lower match score
PRIMARY_KINDS = {m.SourceKind.LEGISLATION, m.SourceKind.OFFICIAL_DATA, m.SourceKind.AUDIT,
                 m.SourceKind.MINISTERIAL_RELEASE}
# Verdicts that rest on silence or on judgement are never published automatically
HOLD_IN_AUTOMATIC_MODE = {m.Status.QUIETLY_DROPPED}
MATCH_MIN_PRIMARY = 0.55     # a bill/Act/dataset that names the program
MATCH_MIN_OTHER = 0.80       # news/analysis must match strongly to be shown at all
# A cancellation must come from the government itself (release, Hansard, legislation), never only from news
CANCEL_TRUSTED_KINDS = {m.SourceKind.MINISTERIAL_RELEASE, m.SourceKind.LEGISLATION}


@dataclass
class AutoReport:
    matches_confirmed: int = 0
    matches_held: int = 0
    proposals_applied: int = 0
    proposals_held: int = 0
    log: list[str] = field(default_factory=list)


def confirm_matches(s: Session, rep: AutoReport, blocked: set[tuple[str, str]] = frozenset()) -> set[str]:
    touched: set[str] = set()
    for link in s.scalars(select(m.EvidenceLink).where(m.EvidenceLink.confirmed.is_(False))):
        if (link.promise_id, link.source.url) in blocked:
            continue   # a person has said this source is not about this promise
        threshold = MATCH_MIN_PRIMARY if link.source.kind in PRIMARY_KINDS else MATCH_MIN_OTHER
        if link.match_score >= threshold:
            link.confirmed, link.confirmed_by = True, AUTHOR
            touched.add(link.promise_id)
            rep.matches_confirmed += 1
            rep.log.append(f"linked {link.source.title[:60]!r} -> {link.promise_id} ({link.match_score})")
        else:
            rep.matches_held += 1
    return touched


# How far along a status is; a proposal may only lower this with strong evidence.
RANK = {m.Status.NOT_STARTED: 0, m.Status.STALLED: 0, m.Status.IN_PROGRESS: 1, m.Status.PARTLY_DELIVERED: 2,
        m.Status.DELIVERED: 3}


def apply_proposals(s: Session, rep: AutoReport, today: dt.date, pinned: set[str] = frozenset()) -> None:
    for prop in s.scalars(select(m.StatusProposal).where(m.StatusProposal.state == "pending")):
        if prop.promise_id in pinned:
            reject(s, prop.id, AUTHOR, "status set by a correction")
            rep.proposals_held += 1
            continue
        promise = s.get(m.Promise, prop.promise_id)
        if promise is not None and promise.term is not None and promise.term.ended is not None:
            # A past government's record is settled history: corrections only, no automatic changes.
            reject(s, prop.id, AUTHOR, "the government that made this promise has ended")
            rep.proposals_held += 1
            continue
        sources = [s.get(m.Source, i) for i in prop.evidence_source_ids]
        if prop.proposed_status == m.Status.CANCELLED and not any(
                src and src.kind in CANCEL_TRUSTED_KINDS for src in sources):
            rep.proposals_held += 1
            continue   # wait for an official statement
        if (prop.proposed_status in RANK and RANK[prop.proposed_status] < RANK.get(prop.current_status, 0)
                and not any(src and src.kind in SHORTFALL_KINDS for src in sources)):
            # Never move a promise backwards on missing evidence: a step back needs official data,
            # an audit or research showing it (same standard as a shortfall).
            reject(s, prop.id, AUTHOR, "a step back needs official data, an audit or research")
            rep.proposals_held += 1
            continue
        if prop.proposed_status in HOLD_IN_AUTOMATIC_MODE:
            # Absence of evidence is not evidence: without a human check, the site shows
            # "no public activity found for N months" instead of a verdict.
            rep.proposals_held += 1
            continue
        approve(s, prop.id, AUTHOR, effective_from=today)
        rep.proposals_applied += 1
        rep.log.append(f"{prop.promise_id}: {prop.current_status.value} -> {prop.proposed_status.value}")


def supersede_stale(s: Session) -> None:
    """If a newer proposal exists for the same promise, older pending ones are closed."""
    seen: set[str] = set()
    for prop in s.scalars(select(m.StatusProposal).where(m.StatusProposal.state == "pending")
                          .order_by(m.StatusProposal.created_at.desc())):
        if prop.promise_id in seen:
            reject(s, prop.id, AUTHOR, "superseded by a newer proposal")
        seen.add(prop.promise_id)


def run(s: Session, today: dt.date | None = None) -> AutoReport:
    today = today or dt.date.today()
    rep = AutoReport()
    fixes = corr.load()
    rep.log.extend(corr.apply(s, fixes, today))
    s.flush()
    touched = confirm_matches(s, rep, corr.unlinked(fixes))
    s.flush()
    # Confirmed evidence can change scores and corroboration, so rescore before proposing
    for link in s.scalars(select(m.EvidenceLink).where(m.EvidenceLink.promise_id.in_(touched))):
        link.reliability, link.reliability_breakdown, link.flags = rescore(
            s, link.source, s.get(m.Promise, link.promise_id), today)
    # Re-check every promise, not only touched ones: time alone can make a promise Stalled/Broken/Dropped
    all_ids = [p.id for p in s.scalars(select(m.Promise))]
    make_proposals(s, all_ids, today)
    supersede_stale(s)
    s.flush()
    apply_proposals(s, rep, today, corr.pinned(fixes))
    return rep
