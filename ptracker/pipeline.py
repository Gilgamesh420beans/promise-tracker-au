"""Ingestion pipeline (spec: 'Pipeline steps').

fetch -> store raw -> upsert sources/instruments/metrics/donations ->
match to promises -> score -> propose status changes -> (editor approves).
"""
from __future__ import annotations

import datetime as dt
import re
import logging
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .ingest.adapters import REGISTRY
from .ingest.base import Batch, Fetcher
from .matching import match
from .scoring import ScoringContext, score_source
from .status_rules import propose

log = logging.getLogger("ptracker.pipeline")
ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "sources.toml"


@dataclass
class RunReport:
    adapter: str
    new_sources: int = 0
    instruments: int = 0
    metrics: int = 0
    donations: int = 0
    promises_added: int = 0
    candidate_matches: int = 0
    proposals: int = 0
    errors: list[str] = field(default_factory=list)


def load_config(path: Path = CONFIG) -> dict:
    with open(path, "rb") as fh:
        return tomllib.load(fh)


def outlet_for(session: Session, url: str) -> m.Outlet | None:
    host = urlparse(url).netloc.lower().removeprefix("www.")
    for o in session.scalars(select(m.Outlet)):
        if any(host == d or host.endswith("." + d) for d in o.domains or []):
            return o
    return None


def party_for(session: Session, name: str) -> str | None:
    """Longest alias wins, so 'Liberal National Party' isn't read as 'Liberal'."""
    low, best, best_len = name.lower(), None, 0
    for p in session.scalars(select(m.Party)):
        for a in p.aliases or []:
            if a.lower() in low and len(a) > best_len:
                best, best_len = p.id, len(a)
    return best


def donations_for_outlet(session: Session, outlet_id: str | None) -> list[dict]:
    if not outlet_id:
        return []
    rows = session.scalars(select(m.Donation).where(m.Donation.donor_outlet_id == outlet_id))
    return [{"party_id": d.recipient_party_id, "financial_year": d.financial_year} for d in rows if d.recipient_party_id]


def rescore(session: Session, src: m.Source, promise: m.Promise | None, today: dt.date | None = None):
    others = 0
    if promise is not None:
        own = next((e.stance for e in promise.evidence if e.source_id == src.id), "context")
        side = {"supports": "agree", "context": "agree", "contradicts": "disagree", "cancellation": "disagree"}
        others = sum(1 for e in promise.evidence
                     if e.source_id != src.id and e.source.independence in (m.Independence.INDEPENDENT,
                                                                             m.Independence.STATISTICAL_AGENCY)
                     and side.get(e.stance) == side.get(own))
    ctx = ScoringContext(promise_topics=promise.topics if promise else [],
                         promise_party_id=promise.party_id if promise else None,
                         independent_corroborations=others,
                         outlet_donations=donations_for_outlet(session, src.outlet_id),
                         today=today or dt.date.today())
    total, breakdown, flags = score_source(src, ctx)
    src.reliability, src.reliability_breakdown, src.flags = total, breakdown, flags
    return total, breakdown, flags


def apply_batch(session: Session, batch: Batch, today: dt.date | None = None) -> RunReport:
    rep = RunReport(batch.adapter, errors=list(batch.errors))
    for r in batch.raw:
        session.add(m.RawFetch(adapter=batch.adapter, url=r["url"], status_code=r["status"],
                               content_hash=r["hash"], path=r["path"]))

    for ir in batch.instruments:
        inst = session.scalar(select(m.Instrument).where(m.Instrument.jurisdiction_code == ir.jurisdiction,
                                                         m.Instrument.type == ir.type,
                                                         m.Instrument.external_id == ir.external_id))
        if inst is None:
            inst = m.Instrument(jurisdiction_code=ir.jurisdiction, type=ir.type, external_id=ir.external_id,
                                title=ir.title)
            session.add(inst)
        for k in ("title", "url", "stage", "introduced_on", "passed_on", "commenced_on", "starts_on", "summary",
                  "checked_on", "promise_ref"):
            v = getattr(ir, k)
            if v is not None:
                setattr(inst, k, v)
        rep.instruments += 1

    for mr in batch.metrics:
        if session.get(m.MetricSeries, mr.series_id) is None:
            rep.errors.append(f"metric series {mr.series_id!r} not defined; add it in the editor first")
            continue
        exists = session.scalar(select(m.MetricPoint).where(m.MetricPoint.series_id == mr.series_id,
                                                            m.MetricPoint.date == mr.date,
                                                            m.MetricPoint.label == mr.label))
        if exists is None:
            session.add(m.MetricPoint(series_id=mr.series_id, date=mr.date, value=mr.value, label=mr.label))
            rep.metrics += 1

    from .donors import branch_state, donor_kind, sector
    outlets = list(session.scalars(select(m.Outlet)))
    seen: dict[tuple, int] = {}
    for dr in batch.donations:
        key = (dr.jurisdiction, dr.donor_name, dr.recipient_name, dr.financial_year, dr.amount_aud, dr.receipt_type)
        seen[key] = seen.get(key, 0) + 1
        exists = session.scalar(select(m.Donation).where(
            m.Donation.jurisdiction == dr.jurisdiction, m.Donation.donor_name == dr.donor_name,
            m.Donation.recipient_name == dr.recipient_name, m.Donation.financial_year == dr.financial_year,
            m.Donation.amount_aud == dr.amount_aud, m.Donation.receipt_type == dr.receipt_type,
            m.Donation.seq == seen[key]))
        if exists is not None:
            continue
        outlet = next((o for o in outlets if any(a.lower() in dr.donor_name.lower() for a in o.donor_aliases or [])), None)
        fy_start = int(dr.financial_year[:4]) if dr.financial_year[:4].isdigit() else 0
        session.add(m.Donation(
            donor_name=dr.donor_name, donor_outlet_id=outlet.id if outlet else None, recipient_name=dr.recipient_name,
            recipient_party_id=party_for(session, dr.recipient_name), amount_aud=dr.amount_aud,
            financial_year=dr.financial_year, register_url=dr.register_url, jurisdiction=dr.jurisdiction,
            branch_state=branch_state(dr.recipient_name), receipt_type=dr.receipt_type,
            donor_kind=donor_kind(dr.donor_name), sector=sector(dr.donor_name, dr.receipt_type), seq=seen[key],
            disclosure_threshold_note=None if dr.jurisdiction != "FED" else (
                "federal threshold above $5,000" if fy_start >= 2027 else "federal threshold about $13,000–$17,300 (indexed)")))
        rep.donations += 1
    for pr in batch.party_returns:
        row = session.scalar(select(m.PartyReturn).where(m.PartyReturn.jurisdiction == pr.jurisdiction,
                                                          m.PartyReturn.recipient_name == pr.recipient_name,
                                                          m.PartyReturn.financial_year == pr.financial_year))
        if row is None:
            party = party_for(session, pr.recipient_name)
            if party is None:
                continue   # not a party we track (e.g. an associated entity)
            session.add(m.PartyReturn(jurisdiction=pr.jurisdiction, recipient_name=pr.recipient_name, party_id=party,
                                      branch_state=branch_state(pr.recipient_name), financial_year=pr.financial_year,
                                      total_receipts=pr.total_receipts, register_url=pr.register_url))
        else:
            row.total_receipts = pr.total_receipts   # amended returns replace earlier figures
    session.flush()

    rep.promises_added = import_promises(session, batch.promises)
    session.flush()

    promises = list(session.scalars(select(m.Promise)))
    touched: set[str] = set()
    for sr in batch.sources:
        if not sr.url:
            continue
        src = session.scalar(select(m.Source).where(m.Source.url == sr.url))
        if src is not None:
            continue  # already have it; content changes are caught by raw hashes
        outlet = outlet_for(session, sr.url)
        author = None
        if sr.author:
            author = session.scalar(select(m.Author).where(m.Author.name == sr.author,
                                                           m.Author.outlet_id == (outlet.id if outlet else None)))
            if author is None:
                author = m.Author(name=sr.author, outlet_id=outlet.id if outlet else None)
                session.add(author)
                session.flush()
        src = m.Source(kind=sr.kind, independence=sr.independence, url=sr.url, title=sr.title[:500],
                       publisher=sr.publisher, outlet_id=outlet.id if outlet else None,
                       author_id=author.id if author else None, published_at=sr.published_at, label=sr.label,
                       feed_excerpt=sr.feed_excerpt, has_named_author=author is not None,
                       has_date=sr.published_at is not None, links_to_data=sr.links_to_data,
                       method_explained=sr.method_explained, adapter=batch.adapter, jurisdiction=sr.jurisdiction,
                       fetched_at=dt.datetime.now(dt.timezone.utc))
        session.add(src)
        session.flush()
        rep.new_sources += 1
        matches = match(sr.text_for_matching or sr.title, sr.kind, promises, sr.jurisdiction)
        for mt in matches:
            session.add(m.EvidenceLink(promise_id=mt.promise_id, source_id=src.id, layer=mt.layer,
                                       stance=mt.stance, match_score=mt.score, confirmed=False))
            touched.add(mt.promise_id)
            rep.candidate_matches += 1
        session.flush()
        rescore(session, src, None, today)
        for link in session.scalars(select(m.EvidenceLink).where(m.EvidenceLink.source_id == src.id)):
            link.reliability, link.reliability_breakdown, link.flags = rescore(
                session, src, session.get(m.Promise, link.promise_id), today)

    # Instruments that name a promise's keywords become milestones (still need editor confirmation via proposals)
    for inst in session.scalars(select(m.Instrument)):
        for mt in match(inst.title, m.SourceKind.LEGISLATION, promises, inst.jurisdiction_code):
            p = session.get(m.Promise, mt.promise_id)
            for mtype, d in (("introduced", inst.introduced_on), ("passed", inst.passed_on),
                             ("commenced", inst.commenced_on)):
                if d and not any(x.type == mtype and x.instrument_id == inst.id for x in p.milestones):
                    src = session.scalar(select(m.Source).where(m.Source.url == inst.url)) if inst.url else None
                    p.milestones.append(m.Milestone(type=mtype, date=d, label=inst.title[:200], instrument_id=inst.id,
                                                    source_id=src.id if src else None))
                    touched.add(p.id)
    session.flush()
    rep.proposals = make_proposals(session, touched, today)
    return rep


def _slug(text: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


def term_for_promise(session: Session, code: str, party_id: str, made_on: dt.date) -> m.GovernmentTerm | None:
    """The government a promise belongs to: the party's term that began within five months after it was made
    (an election promise), else the party's term running when it was made. None: not in government then."""
    terms = [t for t in session.scalars(select(m.GovernmentTerm).where(m.GovernmentTerm.jurisdiction_code == code,
                                                                      m.GovernmentTerm.party_id == party_id))]
    # a term starting soon after the promise wins (a re-elected government's campaign promise is for its new term)
    after = [t for t in terms if made_on < t.sworn_in <= made_on + dt.timedelta(days=150)]
    if after:
        return min(after, key=lambda t: t.sworn_in)
    for t in terms:
        if t.sworn_in <= made_on and (t.ended is None or made_on < t.ended):
            return t
    return None


def import_promises(session: Session, records) -> int:
    """Create promises from official commitment lists. Existing ones (same source_ref) are left alone."""
    from .queries import current_term
    n = 0
    for r in records:
        if session.scalar(select(m.Promise).where(m.Promise.source_ref == r.external_id)):
            continue
        party_id = party_for(session, r.party_name)
        if party_id is None:
            continue
        term = term_for_promise(session, r.jurisdiction, party_id, r.made_on)
        governing = term is not None
        pid = f"{r.jurisdiction.lower()}-{party_id}-{_slug(r.title)}"
        if session.get(m.Promise, pid):
            pid = f"{pid}-{_slug(r.external_id)[-12:]}"
        p = m.Promise(id=pid, jurisdiction_code=r.jurisdiction, party_id=party_id, title=r.title,
                      made_on=r.made_on, made_at_url=r.source_url, portfolio=r.portfolio, cost_aud=r.cost_aud,
                      term_id=term.id if governing else None, made_in_government=False,
                      keywords=[r.title] if len(r.title) < 80 else [], source_ref=r.external_id,
                      topics=[r.portfolio.lower()] if r.portfolio else [], origin="official list",
                      issues=list(r.issues or []))
        p.statuses.append(m.StatusChange(status=m.Status.NOT_STARTED, effective_from=r.made_on,
                                         reason="Imported from a list of election commitments.",
                                         approved_by="automatic import"))
        session.add(p)
        session.flush()
        if r.status and r.status_source:
            _initial_status(session, p, r)
        n += 1
    return n


def _source_kind_for(url: str) -> tuple[m.SourceKind, m.Independence]:
    host = url.split("/")[2].lower() if "//" in url else url.lower()
    if "parliament" in host or host.startswith("hansard"):
        return m.SourceKind.LEGISLATION if "legislation" in host else m.SourceKind.MINISTERIAL_RELEASE, m.Independence.MINISTER
    if host.endswith("gov.au") or host in ("arr.news", "www.miragenews.com", "miragenews.com"):   # incl. republished releases
        return m.SourceKind.MINISTERIAL_RELEASE, m.Independence.MINISTER
    if host.endswith("wikipedia.org"):   # encyclopedia summary of the public record: a pointer, not a primary source
        return m.SourceKind.ANALYSIS, m.Independence.INDEPENDENT
    if any(p in host for p in ("alp.org.au", "liberal.org.au", "clp.org.au", "lnp.org.au", "actlabor")):
        return m.SourceKind.PARTY, m.Independence.PARTY
    return m.SourceKind.NEWS, m.Independence.INDEPENDENT


def _initial_status(session: Session, p: m.Promise, r) -> None:
    """A starting status from initial research, recorded with the source that shows it.

    Labelled as initial research; from then on the automatic rules take over like any other promise."""
    try:
        status = m.Status(r.status)
    except ValueError:
        return
    src = session.scalar(select(m.Source).where(m.Source.url == r.status_source))
    if src is None:
        kind, indep = _source_kind_for(r.status_source)
        src = m.Source(kind=kind, independence=indep, url=r.status_source, adapter="initial research",
                       title=(r.status_note or p.title)[:500],
                       publisher=re.sub(r"^www\.", "", r.status_source.split("/")[2]) if "//" in r.status_source else None,
                       published_at=r.status_date)
        session.add(src)
        session.flush()
    if not session.scalar(select(m.EvidenceLink).where(m.EvidenceLink.promise_id == p.id,
                                                       m.EvidenceLink.source_id == src.id)):
        session.add(m.EvidenceLink(promise_id=p.id, source_id=src.id, layer=3, stance="supports",
                                   match_score=1.0, confirmed=True, confirmed_by="initial research",
                                   ai_summary=r.status_note))
    if status != m.Status.NOT_STARTED:
        note = r.status_note or "see linked source"
        if src.independence == m.Independence.MINISTER:
            note += " Source is the government's own statement."
        p.statuses.append(m.StatusChange(status=status, effective_from=r.status_date or p.made_on,
                                         reason=f"Initial research: {note}", approved_by="initial research (sourced)",
                                         evidence_source_ids=[src.id]))


def make_proposals(session: Session, promise_ids, today: dt.date | None = None) -> int:
    n = 0
    for pid in promise_ids:
        p = session.get(m.Promise, pid)
        session.refresh(p)
        prop = propose(p, today)
        if prop.status == p.status or prop.blocked:
            continue
        pending = session.scalar(select(m.StatusProposal).where(m.StatusProposal.promise_id == pid,
                                                                m.StatusProposal.state == "pending",
                                                                m.StatusProposal.proposed_status == prop.status))
        if pending is None:
            session.add(m.StatusProposal(promise_id=pid, current_status=p.status, proposed_status=prop.status,
                                         reason=prop.reason, evidence_source_ids=prop.evidence_source_ids))
            n += 1
    return n


def run_adapter(session: Session, name: str, cfg: dict | None = None, offline: bool | None = None,
                fixture_dir: Path | None = None, today: dt.date | None = None) -> RunReport:
    cfg = cfg if cfg is not None else load_config().get(name, {})
    fetcher = Fetcher(name, offline=offline, fixture_dir=fixture_dir)
    batch = REGISTRY[name](cfg, fetcher).run()
    rep = apply_batch(session, batch, today)
    log.info("%s: %s", name, rep)
    return rep


def rescore_all(session: Session, today: dt.date | None = None) -> int:
    n = 0
    for link in session.scalars(select(m.EvidenceLink)):
        link.reliability, link.reliability_breakdown, link.flags = rescore(
            session, link.source, session.get(m.Promise, link.promise_id), today)
        n += 1
    for src in session.scalars(select(m.Source).where(m.Source.reliability.is_(None))):
        rescore(session, src, None, today)
        n += 1
    return n
