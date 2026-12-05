"""Public read API + editor endpoints (FastAPI).

Run:  uvicorn ptracker.api:app --reload
Docs: http://localhost:8000/docs
"""
from __future__ import annotations

import datetime as dt
import os
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from . import queries as q
from . import review
from .db import SessionLocal
from .scoring import BANDS, METHOD_VERSION, TYPE_SCORES, WEIGHTS

app = FastAPI(title="Promise Tracker AU API", version="0.1.0",
              description="Australian political promises, the evidence behind each status, and source reliability.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"])

Zoom = Literal["month", "quarter", "fy", "year", "term", "decade"]
DateField = Literal["made_on", "deadline", "delivered_on", "last_change"]
Sort = Literal["newest", "oldest", "deadline", "overdue", "cost", "reliability", "recently_moved"]
EDITOR_TOKEN = os.environ.get("PT_EDITOR_TOKEN", "change-me")


def db():
    s = SessionLocal()
    try:
        yield s
        s.commit()
    finally:
        s.close()


PRIVATE_FIELDS = ("verify_note",)   # editor-only notes never leave the API publicly


def public(d: dict) -> dict:
    return {k: v for k, v in d.items() if k not in PRIVATE_FIELDS}


def today() -> dt.date:
    override = os.environ.get("PT_TODAY")
    return dt.date.fromisoformat(override) if override else dt.date.today()


def editor(x_editor_token: str = Header(...), x_editor_name: str = Header(...)) -> str:
    if x_editor_token != EDITOR_TOKEN:
        raise HTTPException(403, "bad editor token")
    return x_editor_name


@app.get("/api/jurisdictions")
def jurisdictions(s: Session = Depends(db)):
    return [public(q.jurisdiction_summary(s, j.code, today())) for j in s.scalars(select(m.Jurisdiction))]


@app.get("/api/jurisdictions/{code}")
def jurisdiction(code: str, s: Session = Depends(db)):
    if not s.get(m.Jurisdiction, code.upper()):
        raise HTTPException(404)
    out = public(q.jurisdiction_summary(s, code.upper(), today()))
    out["terms"] = [{"id": t.id, "label": t.label, "start": t.start, "end": t.end} for t in q.terms_for(s, code.upper())]
    return out


@app.get("/api/jurisdictions/{code}/board")
def board(code: str, zoom: Zoom | None = None, period: str | None = None, date_field: DateField = "made_on",
          sort: Sort = "overdue", swimlane: Literal["portfolio", "topic", "party"] = "portfolio",
          include_past_terms: bool = False, s: Session = Depends(db)):
    return q.board(s, code.upper(), today(), zoom, period, date_field, sort, swimlane, include_past_terms)


@app.get("/api/jurisdictions/{code}/timeline")
def timeline(code: str, zoom: Zoom = "term", date_field: DateField = "made_on", sort: Sort = "newest",
             start: dt.date | None = None, end: dt.date | None = None, s: Session = Depends(db)):
    return q.timeline(s, code.upper(), today(), zoom, date_field, start, end, sort)


@app.get("/api/promises")
def promises(jurisdiction: str | None = None, party: str | None = None, status: str | None = None,
             topic: str | None = None, search: str | None = Query(None, alias="q", max_length=100), sort: Sort = "newest",
             s: Session = Depends(db)):
    from .timeline import SORTS
    stmt = select(m.Promise)
    if jurisdiction:
        stmt = stmt.where(m.Promise.jurisdiction_code == jurisdiction.upper())
    if party:
        stmt = stmt.where(m.Promise.party_id == party)
    items = [public(q.promise_dict(p, today())) for p in s.scalars(stmt)]
    if status:
        items = [i for i in items if i["status"].lower() == status.lower()]
    if topic:
        items = [i for i in items if topic.lower() in [t.lower() for t in i["topics"]]]
    if search:
        words = search.lower().split()
        items = [i for i in items
                 if all(w in " ".join([i["title"], i["portfolio"] or "", *i["topics"]]).lower() for w in words)]
    key, rev = SORTS[sort]
    return sorted(items, key=key, reverse=rev)


@app.get("/api/promises/{pid}")
def promise(pid: str, s: Session = Depends(db)):
    p = s.get(m.Promise, pid)
    if not p:
        raise HTTPException(404)
    out = public(q.promise_dict(p, today(), full=True))
    out["metrics"] = [{"id": ser.id, "name": ser.name, "unit": ser.unit, "publisher": ser.publisher,
                       "government_reported": ser.independence == m.Independence.MINISTER,
                       "points": [{"date": pt.date, "value": pt.value, "label": pt.label} for pt in ser.points]}
                      for ser in (s.get(m.MetricSeries, i) for i in p.metric_series_ids) if ser]
    return out


@app.get("/api/outlets/{oid}")
def outlet(oid: str, s: Session = Depends(db)):
    o = s.get(m.Outlet, oid)
    if not o:
        raise HTTPException(404)
    dons = list(s.scalars(select(m.Donation).where(m.Donation.donor_outlet_id == oid)))
    return q.outlet_dict(o, dons)


@app.get("/api/parties/{pid}")
def party(pid: str, s: Session = Depends(db)):
    p = s.get(m.Party, pid)
    if not p:
        raise HTTPException(404)
    dons = list(s.scalars(select(m.Donation).where(m.Donation.recipient_party_id == pid)))
    by_donor: dict[str, float] = {}
    for d in dons:
        by_donor[d.donor_name] = by_donor.get(d.donor_name, 0) + d.amount_aud
    return {"id": p.id, "name": p.name, "colour": p.colour, "founded": p.founded, "history_md": p.history_md,
            "top_donors": sorted(({"donor": k, "total_aud": v} for k, v in by_donor.items()),
                                 key=lambda x: -x["total_aud"])[:20]}


@app.get("/api/methodology")
def methodology():
    return {"version": METHOD_VERSION, "formula": "R = 0.30T + 0.20I + 0.15H + 0.15C + 0.10X + 0.10F",
            "weights": WEIGHTS, "type_scores": {k.value: v for k, v in TYPE_SCORES.items()},
            "bands": [{"min": lo, "label": name} for lo, name in BANDS]}


class CorrectionIn(BaseModel):
    target: str
    text: str
    contact: str | None = None


@app.post("/api/corrections", status_code=201)
def correction(body: CorrectionIn, s: Session = Depends(db)):
    c = m.CorrectionRequest(target=body.target, text=body.text[:5000], contact=body.contact)
    s.add(c)
    s.flush()
    return {"id": c.id, "state": c.state}


# ---------------------------------------------------------------- editors
@app.get("/api/review/proposals")
def proposals(who: str = Depends(editor), s: Session = Depends(db)):
    return [{"id": p.id, "promise_id": p.promise_id, "from": p.current_status.value, "to": p.proposed_status.value,
             "reason": p.reason, "evidence_source_ids": p.evidence_source_ids, "created_at": p.created_at}
            for p in review.pending(s)]


@app.get("/api/review/matches")
def matches(who: str = Depends(editor), s: Session = Depends(db)):
    return [{"id": e.id, "promise_id": e.promise_id, "source": q.source_brief(e.source), "stance": e.stance,
             "match_score": e.match_score} for e in review.pending_matches(s)]


class Decision(BaseModel):
    approve: bool
    note: str | None = None
    effective_from: dt.date | None = None


@app.post("/api/review/proposals/{pid}")
def decide(pid: int, body: Decision, who: str = Depends(editor), s: Session = Depends(db)):
    if body.approve:
        ch = review.approve(s, pid, who, body.note, body.effective_from)
        return {"approved": True, "status": ch.status.value}
    review.reject(s, pid, who, body.note or "rejected")
    return {"approved": False}


@app.post("/api/review/matches/{lid}")
def decide_match(lid: int, keep: bool = Query(True), who: str = Depends(editor), s: Session = Depends(db)):
    review.confirm_match(s, lid, who, keep)
    return {"kept": keep}
