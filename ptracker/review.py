"""Editor review queue: every public status change has a named approver."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m


def pending(s: Session) -> list[m.StatusProposal]:
    return list(s.scalars(select(m.StatusProposal).where(m.StatusProposal.state == "pending")
                          .order_by(m.StatusProposal.created_at)))


def pending_matches(s: Session) -> list[m.EvidenceLink]:
    return list(s.scalars(select(m.EvidenceLink).where(m.EvidenceLink.confirmed.is_(False))
                          .order_by(m.EvidenceLink.match_score.desc())))


def confirm_match(s: Session, link_id: int, editor: str, keep: bool = True) -> None:
    link = s.get(m.EvidenceLink, link_id)
    if keep:
        link.confirmed, link.confirmed_by = True, editor
    else:
        s.delete(link)


def approve(s: Session, proposal_id: int, editor: str, note: str | None = None,
            effective_from: dt.date | None = None) -> m.StatusChange:
    prop = s.get(m.StatusProposal, proposal_id)
    if prop.state != "pending":
        raise ValueError("proposal already reviewed")
    if not editor:
        raise ValueError("an editor name is required")
    change = m.StatusChange(promise_id=prop.promise_id, status=prop.proposed_status,
                            effective_from=effective_from or dt.date.today(),
                            reason=prop.reason + (f" Editor note: {note}" if note else ""),
                            evidence_source_ids=prop.evidence_source_ids, approved_by=editor)
    s.add(change)
    prop.state, prop.reviewer, prop.review_note = "approved", editor, note
    prop.reviewed_at = dt.datetime.now(dt.timezone.utc)
    return change


def reject(s: Session, proposal_id: int, editor: str, note: str) -> None:
    prop = s.get(m.StatusProposal, proposal_id)
    prop.state, prop.reviewer, prop.review_note = "rejected", editor, note
    prop.reviewed_at = dt.datetime.now(dt.timezone.utc)
