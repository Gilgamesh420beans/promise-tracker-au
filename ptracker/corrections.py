"""Corrections: the one place a person can overrule the automatic rules.

config/corrections.csv, one row per correction:

    promise_id,action,value,note
    fed-2025-kap,unlink,https://example.com/wrong-article,Article is about a different program
    vic-2026-wilson-1,status,In progress,Funding confirmed in budget paper 3 p.41

Actions
  unlink  value = a source URL. That source is detached from the promise and never re-linked.
  status  value = a status name (e.g. "In progress"). The promise is set to it, and the automatic
          rules leave that promise alone until the row is removed.

Every correction is public: it appears in the promise's history as "Correction: <note>".
"""
from __future__ import annotations

import csv
import datetime as dt
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m

PATH = Path(__file__).resolve().parent.parent / "config" / "corrections.csv"
AUTHOR = "correction"


@dataclass(frozen=True)
class Correction:
    promise_id: str
    action: str
    value: str
    note: str


def load(path: Path = PATH) -> list[Correction]:
    if not path.exists():
        return []
    out = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            pid, action = (row.get("promise_id") or "").strip(), (row.get("action") or "").strip().lower()
            if not pid or pid.startswith("#") or action not in {"unlink", "status"}:
                continue
            note = (row.get("note") or "").strip()
            if not note:
                raise ValueError(f"correction for {pid} needs a note explaining why")
            out.append(Correction(pid, action, (row.get("value") or "").strip(), note))
    return out


def unlinked(corrections: list[Correction]) -> set[tuple[str, str]]:
    return {(c.promise_id, c.value) for c in corrections if c.action == "unlink"}


def pinned(corrections: list[Correction]) -> set[str]:
    return {c.promise_id for c in corrections if c.action == "status"}


def apply(s: Session, corrections: list[Correction], today: dt.date) -> list[str]:
    log = []
    blocked = unlinked(corrections)
    for link in s.scalars(select(m.EvidenceLink)):
        if (link.promise_id, link.source.url) in blocked and link.confirmed_by != AUTHOR:
            link.confirmed, link.confirmed_by = False, AUTHOR
            log.append(f"unlinked {link.source.url} from {link.promise_id}")
    for c in corrections:
        if c.action != "status":
            continue
        p = s.get(m.Promise, c.promise_id)
        if p is None:
            log.append(f"correction skipped: no promise {c.promise_id}")
            continue
        try:
            status = m.Status(c.value)
        except ValueError:
            raise ValueError(f"correction for {c.promise_id}: unknown status {c.value!r}") from None
        if p.status != status:
            p.statuses.append(m.StatusChange(status=status, effective_from=today,
                                             reason=f"Correction: {c.note}", approved_by=AUTHOR))
            log.append(f"{p.id}: set to {status.value} by correction")
    return log
