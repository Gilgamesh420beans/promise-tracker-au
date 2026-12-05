"""Past governments from config/history.toml, so timelines show who governed before the current term."""
from __future__ import annotations

import datetime as dt
import tomllib
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m

PATH = Path(__file__).resolve().parent.parent / "config" / "history.toml"


def sync(s: Session, path: Path = PATH) -> int:
    """Add any listed term that isn't in the database yet. Never deletes or edits existing terms."""
    added = 0
    for t in tomllib.load(open(path, "rb")).get("term", []):
        start = dt.date.fromisoformat(t["start"])
        if s.scalar(select(m.GovernmentTerm).where(m.GovernmentTerm.jurisdiction_code == t["jurisdiction"],
                                                   m.GovernmentTerm.sworn_in == start)):
            continue
        leader = s.scalar(select(m.Person).where(m.Person.name == t["leader"]))
        if leader is None:
            leader = m.Person(name=t["leader"], party_id=t["party"])
            s.add(leader)
            s.flush()
        s.add(m.GovernmentTerm(jurisdiction_code=t["jurisdiction"], party_id=t["party"], leader_id=leader.id,
                               label=t["label"], sworn_in=start, ended=dt.date.fromisoformat(t["end"])))
        added += 1
    s.flush()
    return added


def governments(s: Session, code: str, today: dt.date) -> list[dict]:
    """Every government on record for a jurisdiction, oldest first, with how many promises it has here."""
    out = []
    for t in sorted(s.scalars(select(m.GovernmentTerm).where(m.GovernmentTerm.jurisdiction_code == code)),
                    key=lambda t: t.sworn_in):
        ps = list(s.scalars(select(m.Promise).where(m.Promise.term_id == t.id)))
        done = sum(p.status in (m.Status.DELIVERED, m.Status.PARTLY_DELIVERED) for p in ps)
        out.append({"id": t.id, "label": t.label, "party": t.party_id, "leader": t.leader.name if t.leader else None,
                    "start": t.sworn_in, "end": t.ended, "current": t.ended is None,
                    "promises": len(ps), "delivered_pct": round(100 * done / len(ps)) if ps else None,
                    "promise_list": [{"id": p.id, "title": p.title, "status": p.status.value}
                                     for p in sorted(ps, key=lambda p: p.made_on)] if t.ended else []})
    return out
