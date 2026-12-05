"""Turn evidence into a *proposed* status (spec: 'Promise model and status rules').

The engine never changes a public status by itself: it creates a
StatusProposal that an editor approves or rejects.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .models import Promise, SourceKind, Status

STALL_DAYS = 365
SHORTFALL_KINDS = {SourceKind.OFFICIAL_DATA, SourceKind.AUDIT, SourceKind.PEER_REVIEWED}
STRONG_EVIDENCE = 85.0          # Delivered/Broken need at least one source this strong

BOARD_COLUMNS = ["Not started", "In progress", "Partly delivered", "Delivered", "Stalled", "Off track"]
OFF_TRACK = {Status.BROKEN, Status.CANCELLED, Status.QUIETLY_DROPPED}


def board_column(status: Status) -> str:
    if status in OFF_TRACK:
        return "Off track"
    if status == Status.ENDED_WITH_GOVERNMENT:
        return "Off track"
    return status.value


@dataclass
class Proposal:
    status: Status
    reason: str
    evidence_source_ids: list[int]
    blocked: str | None = None      # why it can't be auto-proposed (e.g. weak evidence)


def _instruments(p: Promise):
    return [m for m in p.milestones if m.type in {"funded", "introduced", "passed", "commenced"}]


def propose(p: Promise, today: dt.date | None = None) -> Proposal:
    today = today or dt.date.today()
    if p.term_id is None:
        # Opposition/crossbench commitments: they can't be delivered from outside government, so never judged
        return Proposal(p.status, "Commitment by a party not in government; tracked, not judged.", [])
    links = [e for e in p.evidence if e.confirmed]
    strong = [e for e in links if (e.reliability if e.reliability is not None else e.source.reliability or 0) >= STRONG_EVIDENCE]
    ids = lambda es: [e.source_id for e in es]  # noqa: E731

    # 1. Announced cancellation (ministerial statement, Hansard, release)
    cancels = [e for e in links if e.stance == "cancellation"]
    if cancels:
        return Proposal(Status.CANCELLED, "Party publicly said it will not proceed.", ids(cancels))

    steps = _instruments(p)
    commenced = [m for m in steps if m.type == "commenced"]
    latest = max((m.date for m in steps), default=None)

    # 2. Delivered / partly delivered
    if commenced:
        # Only official data, audits or independent research can downgrade a delivered promise; news can't
        shortfall = [e for e in links if e.stance == "contradicts" and e.source.kind in SHORTFALL_KINDS]
        status = Status.PARTLY_DELIVERED if shortfall else Status.DELIVERED
        late = p.deadline and commenced[0].date > p.deadline
        if late:
            status = Status.PARTLY_DELIVERED
        reason = "Law or program commenced" + (" after the promised deadline" if late else "") + \
                 ("; evidence of a shortfall against the target" if shortfall else "") + "."
        prop = Proposal(status, reason, ids(strong or links))
        if not strong:
            prop.blocked = "Needs at least one source scoring 85+ before it can be marked delivered."
        return prop

    # 3. Deadline passed without delivery -> Broken
    if p.deadline and today > p.deadline:
        prop = Proposal(Status.BROKEN, f"Deadline {p.deadline.isoformat()} passed without delivery.", ids(strong))
        if not strong:
            prop.blocked = "Needs at least one source scoring 85+ before it can be marked broken."
        return prop

    # 4. Activity, but nothing for a year -> Stalled
    if steps:
        if latest and (today - latest).days > STALL_DAYS:
            return Proposal(Status.STALLED, f"No recorded movement since {latest.isoformat()}.", ids(links))
        step_sources = [x.source_id for x in steps if x.source_id]
        return Proposal(Status.IN_PROGRESS, "Bill introduced, funding allocated or program opened.",
                        sorted(set(ids(links) + step_sources)))

    # 5. No funding, legislation or mention for 12+ months -> Quietly dropped
    last_mention = max((e.source.published_at for e in links if e.source.published_at), default=None)
    # Clock starts at the later of the promise and the start of the government's term,
    # so campaign promises aren't judged for time before the party could act.
    start = max(p.made_on, p.term.sworn_in) if p.term is not None else p.made_on
    reference = max(d for d in (last_mention, start) if d is not None)
    if (today - start).days > STALL_DAYS and (today - reference).days > STALL_DAYS:
        return Proposal(Status.QUIETLY_DROPPED,
                        "No funding, legislation or ministerial mention for over 12 months "
                        "(inferred from absence; editor must check budget papers).", [])
    return Proposal(Status.NOT_STARTED, "No bill, funding or program recorded yet.", [])
