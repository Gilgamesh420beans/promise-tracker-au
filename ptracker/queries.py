"""Read-side helpers shared by the API and the static JSON export."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .scoring import band, promise_confidence
from .status_rules import BOARD_COLUMNS, STRONG_EVIDENCE, board_column
from .timeline import Term, gantt_rows, group, ticks, to_year_fraction


def current_term(s: Session, code: str) -> m.GovernmentTerm | None:
    return s.scalar(select(m.GovernmentTerm).where(m.GovernmentTerm.jurisdiction_code == code,
                                                   m.GovernmentTerm.ended.is_(None)))


def terms_for(s: Session, code: str) -> list[Term]:
    rows = s.scalars(select(m.GovernmentTerm).where(m.GovernmentTerm.jurisdiction_code == code))
    return [Term(t.id, t.label, t.sworn_in, t.ended) for t in rows]


def link_score(e: m.EvidenceLink) -> float | None:
    return e.reliability if e.reliability is not None else e.source.reliability


def promise_dict(p: m.Promise, today: dt.date, full: bool = False) -> dict:
    confirmed = [e for e in p.evidence if e.confirmed]
    cur = p.current
    status_ids = set(cur.evidence_source_ids if cur else [])
    status_scores = [link_score(e) for e in confirmed if e.source_id in status_ids and link_score(e) is not None]
    delivered = next((c.effective_from for c in p.statuses if c.status in (m.Status.DELIVERED, m.Status.PARTLY_DELIVERED)), None)
    conf = promise_confidence(status_scores)
    start = max(p.made_on, p.term.sworn_in) if p.term is not None else p.made_on
    activity = [start] + [x.date for x in p.milestones] + [e.source.published_at for e in confirmed if e.source.published_at]
    last_activity = max(activity)
    d = {
        "id": p.id, "title": p.title, "jurisdiction": p.jurisdiction_code, "party": p.party_id,
        "portfolio": p.portfolio, "topics": p.topics, "issues": p.issues or [], "origin": p.origin,
        "is_aspiration": p.is_aspiration, "made_on": p.made_on, "deadline": p.deadline,
        "cost_aud": p.cost_aud, "status": p.status.value, "board_column": board_column(p.status),
        "outcome": cur.outcome.value if cur and cur.outcome else None,
        "delivered_on": delivered, "last_change": cur.effective_from if cur else p.made_on,
        "days_overdue": (today - p.deadline).days if p.deadline and today > p.deadline and not delivered else 0,
        "confidence": conf, "confidence_band": band(conf) if conf is not None else None,
        "needs_primary_source": p.status in (m.Status.DELIVERED, m.Status.BROKEN)
                                and not any((s or 0) >= STRONG_EVIDENCE for s in status_scores),
        "tried_elsewhere": sorted({c.country for c in p.comparisons}),
        "in_government": p.term_id is not None and p.term is not None and p.term.ended is None,
        "past_government": p.term.label if p.term is not None and p.term.ended is not None else None,
        "last_activity": last_activity,
        "inactive_days": (today - last_activity).days if p.status in (m.Status.NOT_STARTED, m.Status.IN_PROGRESS) else 0,
        "milestones": [{"type": x.type, "date": x.date, "label": x.label} for x in p.milestones],
    }
    if full:
        d.update({
            "quote": p.quote, "made_at_url": p.made_at_url, "target_metric": p.target_metric,
            "target_value": p.target_value,
            "status_history": [{"status": c.status.value, "outcome": c.outcome.value if c.outcome else None,
                                "date": c.effective_from, "reason": c.reason, "approved_by": c.approved_by,
                                "automatic": c.approved_by.startswith("automatic") or c.approved_by.startswith("seed"),
                                "evidence_source_ids": c.evidence_source_ids} for c in p.statuses],
            "evidence": [evidence_dict(e) for e in sorted(confirmed, key=lambda e: (e.layer, -(link_score(e) or 0)))],
            "comparisons": [{"country": c.country, "policy": c.policy_name, "years": c.years,
                             "still_running": c.still_running, "similarity": c.similarity,
                             "similarity_notes": c.similarity_notes, "what_happened": c.what_happened,
                             "verdict": c.verdict, "key_difference": c.key_difference,
                             "scope": c.scope, "origin": c.origin, "cited_text": c.cited_text,
                             "checker_note": c.checker_note,
                             "source": source_brief(c.source) if c.source else None} for c in p.comparisons],
        })
    return d


def source_brief(src: m.Source) -> dict:
    return {"id": src.id, "title": src.title, "url": src.url, "publisher": src.publisher,
            "kind": src.kind.value, "published_at": src.published_at, "reliability": src.reliability,
            "band": band(src.reliability) if src.reliability is not None else None}


def evidence_dict(e: m.EvidenceLink) -> dict:
    src, score = e.source, link_score(e)
    out = source_brief(src) | {
        "layer": e.layer, "stance": e.stance, "reliability": score,
        "band": band(score) if score is not None else None,
        "breakdown": e.reliability_breakdown or src.reliability_breakdown,
        "flags": e.flags if e.reliability is not None else src.flags,
        "summary": src.summary, "label": src.label,
        "government_claim": src.independence in (m.Independence.MINISTER, m.Independence.PARTY),
        "relation": e.relation, "ai_summary": e.ai_summary, "ai_quote": e.ai_quote, "figures": e.figures or [],
    }
    if src.outlet:
        out["outlet"] = outlet_dict(src.outlet)
    if src.author:
        a = src.author
        out["author"] = {"name": a.name, "beat": a.beat, "corrections_3y": a.corrections_3y,
                         "findings_upheld_3y": a.findings_upheld_3y, "factcheck_negative_3y": a.factcheck_negative_3y,
                         "declared_affiliations": a.declared_affiliations}
    return out


def outlet_dict(o: m.Outlet, donations: list[m.Donation] | None = None) -> dict:
    d = {"id": o.id, "name": o.name, "owner_chain": o.owner_chain, "commercial_interests": o.commercial_interests,
         "funding_model": o.funding_model, "track_record_reviewed": o.track_record_reviewed}
    if donations is not None:
        d["donations"] = [{"donor": x.donor_name, "recipient": x.recipient_name, "party": x.recipient_party_id,
                           "amount_aud": x.amount_aud, "financial_year": x.financial_year,
                           "threshold_note": x.disclosure_threshold_note, "register_url": x.register_url}
                          for x in donations]
    return d


def jurisdiction_summary(s: Session, code: str, today: dt.date) -> dict:
    j = s.get(m.Jurisdiction, code)
    t = current_term(s, code)
    promises = list(s.scalars(select(m.Promise).where(m.Promise.jurisdiction_code == code,
                                                      m.Promise.term_id == (t.id if t else None))))
    counts = {c: 0 for c in BOARD_COLUMNS}
    for p in promises:
        counts[board_column(p.status)] += 1
    opp = s.get(m.Person, j.opposition_leader_id) if j.opposition_leader_id else None
    elapsed = None
    if t:
        days = (today - t.sworn_in).days
        term_len = 3 * 365 if code == "FED" else 4 * 365   # federal 3-year terms; states/territories 4 (NT/ACT 4)
        elapsed = round(min(1.0, max(0.0, days / term_len)) * 100)
    delivered = counts["Delivered"] + counts["Partly delivered"]
    return {
        "code": j.code, "name": j.name, "kind": j.kind,
        "government": {"label": t.label, "party": t.party_id, "colour": t.party.colour,
                       "leader": t.leader.name if t.leader else None, "since": t.sworn_in} if t else None,
        "opposition": {"party": j.opposition_party_id, "leader": opp.name if opp else None},
        "crossbench_note": j.crossbench_note,
        "scorecard": counts, "total": len(promises),
        "pace": {"delivered_pct": round(100 * delivered / len(promises)) if promises else None,
                 "term_elapsed_pct": elapsed},
    }


def board(s: Session, code: str, today: dt.date, zoom: str | None = None, period: str | None = None,
          date_field: str = "made_on", sort: str = "overdue", swimlane: str = "portfolio",
          include_past_terms: bool = False) -> dict:
    t = current_term(s, code)
    q = select(m.Promise).where(m.Promise.jurisdiction_code == code)
    if t and not include_past_terms:
        q = q.where(m.Promise.term_id == t.id)
    items = [promise_dict(p, today) for p in s.scalars(q)]
    terms = terms_for(s, code)
    if zoom and period:
        from .timeline import period_key
        items = [i for i in items if i.get(date_field) and period_key(i[date_field], zoom, terms)[0] == period]
    cols = {c: [] for c in BOARD_COLUMNS}
    for i in items:
        cols[i["board_column"]].append(i)
    for c in cols.values():
        from .timeline import SORTS
        key, rev = SORTS[sort]
        c.sort(key=key, reverse=rev)
    lanes = sorted({(i.get(swimlane) if swimlane != "topic" else (i["topics"] or ["Other"])[0]) or "Other" for i in items})
    moved = [i for i in items if i["last_change"] and (today - i["last_change"]).days <= 31]
    return {"jurisdiction": code, "columns": [{"name": c, "items": cols[c]} for c in BOARD_COLUMNS],
            "swimlane": swimlane, "lanes": lanes, "what_moved": moved}


def timeline(s: Session, code: str, today: dt.date, zoom: str = "term", date_field: str = "made_on",
             start: dt.date | None = None, end: dt.date | None = None, sort: str = "newest") -> dict:
    terms = terms_for(s, code)
    if zoom == "decade":
        # one bar per government, with its delivery rate
        rows = []
        for t in sorted(terms, key=lambda t: t.start):
            ps = list(s.scalars(select(m.Promise).where(m.Promise.term_id == t.id)))
            done = sum(p.status in (m.Status.DELIVERED, m.Status.PARTLY_DELIVERED) for p in ps)
            gt = s.get(m.GovernmentTerm, t.id)
            rows.append({"id": f"term-{t.id}", "title": t.label, "start": to_year_fraction(t.start),
                         "party": gt.party_id, "leader": gt.leader.name if gt.leader else None,
                         "end": to_year_fraction(t.end or today), "status": "government",
                         "delivery_rate": round(100 * done / len(ps)) if ps else None, "promises": len(ps)})
        start = start or min((t.start for t in terms), default=today)
        return {"zoom": zoom, "rows": rows, "ticks": ticks(start, end or today, zoom, terms),
                "today": to_year_fraction(today)}
    t = current_term(s, code)
    items = [promise_dict(p, today) for p in s.scalars(select(m.Promise).where(m.Promise.jurisdiction_code == code))
             if not t or p.term_id == t.id or zoom in ("decade",)]
    start = start or min((i["made_on"] for i in items), default=today)
    end = end or max([today] + [i["deadline"] for i in items if i["deadline"]])
    groups = group(items, date_field, zoom, terms, sort)
    return {"zoom": zoom, "date_field": date_field, "today": to_year_fraction(today),
            "ticks": ticks(start, end, zoom, terms), "rows": gantt_rows(items, today),
            "groups": [{"key": g["key"], "label": g["label"], "counts": g["counts"],
                        "promise_ids": [i["id"] for i in g["items"]]} for g in groups.values()]}


# ------------------------------------------------------------------ donations
RECEIPT_ORDER = ["Donation", "Other receipt", "Subscription", "Loan", "Public funding"]


def donations_summary(s: Session, code: str) -> dict:
    """Per party, per year: itemised receipts by type and sector, top organisational donors,
    individuals (counted, never named), and the undisclosed remainder (total reported - itemised)."""
    from collections import defaultdict
    q_rec = select(m.Donation)
    q_tot = select(m.PartyReturn)
    source = "Australian Electoral Commission" if code == "FED" else None
    fallback = False
    if code == "FED":
        q_rec, q_tot = q_rec.where(m.Donation.jurisdiction == "FED"), q_tot.where(m.PartyReturn.jurisdiction == "FED")
    else:
        own = s.scalar(select(m.Donation.id).where(m.Donation.jurisdiction == code).limit(1))
        if own is not None:
            q_rec, q_tot = q_rec.where(m.Donation.jurisdiction == code), q_tot.where(m.PartyReturn.jurisdiction == code)
            source = f"{code} electoral commission"
        else:   # no state register loaded yet: use this state's party branches as reported to the AEC
            q_rec = q_rec.where(m.Donation.jurisdiction == "FED", m.Donation.branch_state == code)
            q_tot = q_tot.where(m.PartyReturn.jurisdiction == "FED", m.PartyReturn.branch_state == code)
            source, fallback = "Australian Electoral Commission (this state's party branches)", True

    rows = [d for d in s.scalars(q_rec) if d.recipient_party_id]
    totals = [t for t in s.scalars(q_tot) if t.party_id]
    years = sorted({d.financial_year for d in rows} | {t.financial_year for t in totals}, reverse=True)
    out_parties = []
    for pid in sorted({d.recipient_party_id for d in rows} | {t.party_id for t in totals}):
        party = s.get(m.Party, pid)
        per_year = {}
        for fy in years:
            ds = [d for d in rows if d.recipient_party_id == pid and d.financial_year == fy]
            tot = sum(t.total_receipts for t in totals if t.party_id == pid and t.financial_year == fy) or None
            if not ds and tot is None:
                continue
            by_type = defaultdict(float)
            by_sector = defaultdict(float)
            orgs = defaultdict(lambda: {"amount": 0.0, "sector": None, "types": set()})
            indiv_names, indiv_sum = set(), 0.0
            for d in ds:
                by_type[d.receipt_type] += d.amount_aud
                if d.receipt_type != "Public funding":
                    by_sector[d.sector] += d.amount_aud
                if d.donor_kind == "individual" and d.receipt_type != "Public funding":
                    indiv_names.add(d.donor_name)
                    indiv_sum += d.amount_aud
                elif d.receipt_type != "Public funding":
                    o = orgs[d.donor_name]
                    o["amount"] += d.amount_aud
                    o["sector"] = d.sector
                    o["types"].add(d.receipt_type)
            itemised = sum(by_type.values())
            per_year[fy] = {
                "total_reported": tot,
                "itemised": itemised,
                "undisclosed": max(0.0, tot - itemised) if tot is not None else None,
                "by_type": [{"type": t, "amount": by_type[t]} for t in RECEIPT_ORDER if by_type.get(t)],
                "by_sector": sorted(({"sector": k, "amount": v} for k, v in by_sector.items()), key=lambda x: -x["amount"]),
                "top_donors": sorted(({"name": k, "amount": v["amount"], "sector": v["sector"], "types": sorted(v["types"])}
                                      for k, v in orgs.items()), key=lambda x: -x["amount"])[:10],
                "organisations": len(orgs),
                "individuals": {"count": len(indiv_names), "amount": indiv_sum},
            }
        if per_year:
            out_parties.append({"party": pid, "name": party.name, "short": party.short, "colour": party.colour,
                                "years": per_year})
    latest = years[0] if years else None
    out_parties.sort(key=lambda p: -((p["years"].get(latest) or {}).get("total_reported")
                                     or (p["years"].get(latest) or {}).get("itemised") or 0))
    reg = next((d.register_url for d in rows if d.register_url), None)
    return {"jurisdiction": code, "source": source, "fallback": fallback, "years": years, "parties": out_parties,
            "register_url": reg, "threshold_note": next((d.disclosure_threshold_note for d in rows if d.disclosure_threshold_note), None)}


# ---------------------------------------------------------------- AI-derived views
def claim_dict(c: m.Claim) -> dict:
    from .ai.grading import LABELS
    return {"id": c.id, "text": c.text, "quote": c.quote, "party": c.party_id, "promise_id": c.promise_id,
            "type": c.claim_type, "direction": c.direction, "grade": c.grade, "grade_label": LABELS.get(c.grade),
            "evidence_cited": c.evidence_cited, "evidence_ref": c.evidence_ref, "checker_note": c.checker_note,
            "context_note": c.context_note, "source": source_brief(c.source)
            | ({"outlet": c.source.outlet.name} if c.source.outlet else {})}


def claims_for(s: Session, promise_id: str) -> dict:
    rows = list(s.scalars(select(m.Claim).where(m.Claim.promise_id == promise_id)))
    rows.sort(key=lambda c: (c.grade, -(c.source.published_at or dt.date.min).toordinal()))
    strong = [c for c in rows if c.grade in ("A", "B")]
    return {"claims": [claim_dict(c) for c in rows],
            "evidence_summary": {"worked": sum(c.direction == "credit" for c in strong),
                                 "did_not_work": sum(c.direction == "blame" for c in strong),
                                 "unsupported": len(rows) - len(strong)}}


def similar_elsewhere(s: Session, p: m.Promise, limit: int = 4) -> list[dict]:
    """Promises with a similar design in other Australian jurisdictions, and how they went."""
    from .matching import tokens
    mine = tokens(p.title) | {k.lower() for k in (p.keywords or [])}
    out = []
    for o in s.scalars(select(m.Promise).where(m.Promise.jurisdiction_code != p.jurisdiction_code)):
        if not set(o.issues or []) & set(p.issues or []):
            continue
        theirs = tokens(o.title)
        if not theirs or not mine:
            continue
        overlap = len(mine & theirs) / min(len(mine), len(theirs))
        if overlap >= 0.4:
            out.append((overlap, {"id": o.id, "title": o.title, "jurisdiction": o.jurisdiction_code,
                                  "party": o.party_id, "status": o.status.value, "made_on": o.made_on}))
    return [d for _, d in sorted(out, key=lambda x: -x[0])[:limit]]


def issues_list(s: Session) -> list[dict]:
    rows = list(s.scalars(select(m.Issue)))
    counts: dict[str, int] = {}
    for p in s.scalars(select(m.Promise)):
        for i in p.issues or []:
            counts[i] = counts.get(i, 0) + 1
    return [{"id": i.id, "name": i.name, "description": i.description, "origin": i.origin,
             "promises": counts.get(i.id, 0)} for i in rows]


TONE_VALUE = {"favourable": 1, "neutral": 0, "unfavourable": -1}


def coverage(s: Session, min_articles: int = 20, by: str = "outlet") -> dict:
    """How each outlet (or author) covers each party, compared with the average of all outlets.

    Net tone = (favourable - unfavourable) / articles mentioning the party. The comparison is relative:
    if a government is doing badly, every outlet's tone toward it drops, so an outlet only stands out when
    it differs from the others over the same stories and period.
    """
    media = {m.SourceKind.NEWS, m.SourceKind.OPINION, m.SourceKind.ANALYSIS}
    readings = [r for r in s.scalars(select(m.SourceReading)) if r.source.kind in media]   # media only, not releases
    claims_by_source: dict[int, list[m.Claim]] = {}
    for c in s.scalars(select(m.Claim)):
        claims_by_source.setdefault(c.source_id, []).append(c)
    groups: dict[str, dict] = {}
    overall: dict[str, list[int]] = {}
    for r in readings:
        src = r.source
        key = (src.outlet_id or src.publisher) if by == "outlet" else (src.author.name if src.author else None)
        if not key:
            continue
        g = groups.setdefault(key, {"articles": 0, "tone": {}, "framing": {}, "claims": {"A": 0, "B": 0, "C": 0, "D": 0},
                                    "summary_only": 0, "name": src.outlet.name if (by == "outlet" and src.outlet)
                                    else key, "outlet_id": src.outlet_id})
        g["articles"] += 1
        g["summary_only"] += r.read_from == "summary"
        for t in r.tones:
            v = TONE_VALUE.get(t.get("tone"), 0)
            g["tone"].setdefault(t["party_id"], []).append(v)
            overall.setdefault(t["party_id"], []).append(v)
        for f in r.framing:
            g["framing"][f["type"]] = g["framing"].get(f["type"], 0) + 1
        for c in claims_by_source.get(src.id, []):
            g["claims"][c.grade] += 1
    avg = {p: sum(v) / len(v) for p, v in overall.items() if v}
    out = []
    for key, g in groups.items():
        parties = []
        for pid, vals in g["tone"].items():
            n = len(vals)
            net = sum(vals) / n
            parties.append({"party": pid, "articles": n,
                            "favourable": sum(v > 0 for v in vals), "neutral": sum(v == 0 for v in vals),
                            "unfavourable": sum(v < 0 for v in vals),
                            "net": round(net, 2), "vs_average": round(net - avg.get(pid, 0), 2)})
        total_claims = sum(g["claims"].values())
        out.append({"key": key, "name": g["name"], "outlet_id": g["outlet_id"], "articles": g["articles"],
                    "enough": g["articles"] >= min_articles, "summary_only": g["summary_only"],
                    "parties": sorted(parties, key=lambda x: -x["articles"]),
                    "framing": dict(sorted(g["framing"].items(), key=lambda x: -x[1])),
                    "framing_per_10": round(10 * sum(g["framing"].values()) / g["articles"], 1),
                    "claims": g["claims"],
                    "evidence_backed_pct": round(100 * (g["claims"]["A"] + g["claims"]["B"]) / total_claims)
                    if total_claims else None})
    out.sort(key=lambda x: -x["articles"])
    return {"by": by, "min_articles": min_articles, "average_net": {k: round(v, 2) for k, v in avg.items()},
            "groups": out}


def recent_claims(s: Session, limit: int = 200) -> list[dict]:
    """Every graded claim in media coverage, newest first, for the 'Claims checked' page."""
    rows = sorted(s.scalars(select(m.Claim)), key=lambda c: (c.source.published_at or dt.date.min), reverse=True)
    return [claim_dict(c) for c in rows[:limit]]


_FINISHED = ("act", "assent", "not proceeding", "lapsed", "negatived", "withdrawn", "failed", "removed")


def upcoming(s: Session, code: str, today: dt.date) -> list[dict]:
    """Bills still before parliament, and passed laws or announced changes that haven't started yet."""
    out = []
    for i in s.scalars(select(m.Instrument).where(m.Instrument.jurisdiction_code == code,
                                                  m.Instrument.type.in_(("bill", "change", "plan")))):
        stage = (i.stage or "").lower()
        started = i.starts_on is not None and i.starts_on <= today
        finished_bill = i.type == "bill" and any(w in stage for w in _FINISHED)
        if started or finished_bill or (i.commenced_on and i.commenced_on <= today):
            continue
        promise = None
        if i.promise_ref:
            p = s.scalar(select(m.Promise).where(m.Promise.source_ref == i.promise_ref))
            promise = {"id": p.id, "title": p.title} if p else None
        out.append({"title": i.title, "kind": i.type, "stage": i.stage, "summary": i.summary, "url": i.url,
                    "introduced_on": i.introduced_on, "passed_on": i.passed_on, "starts_on": i.starts_on,
                    "checked_on": i.checked_on, "promise": promise,
                    "passed": i.passed_on is not None})
    # starting soonest first, then bills newest first
    out.sort(key=lambda d: (d["starts_on"] is None, d["starts_on"] or dt.date.max,
                            -(d["introduced_on"] or dt.date.min).toordinal()))
    return out


RELATION_LABEL = {"keeps": "Keeps a promise", "partly": "Partly keeps a promise", "breaks": "Goes against a promise",
                  "not-promised": "Not an election promise"}


def _change_dict(s: Session, i: m.Instrument) -> dict:
    p = s.scalar(select(m.Promise).where(m.Promise.source_ref == i.promise_ref)) if i.promise_ref else None
    term = s.scalar(select(m.GovernmentTerm).where(
        m.GovernmentTerm.jurisdiction_code == i.jurisdiction_code, m.GovernmentTerm.sworn_in <= i.passed_on,
        (m.GovernmentTerm.ended.is_(None)) | (m.GovernmentTerm.ended > i.passed_on))
        .order_by(m.GovernmentTerm.sworn_in.desc())) if i.passed_on else None
    return {"title": i.title, "date": i.passed_on, "summary": i.summary, "url": i.url, "checked_on": i.checked_on,
            "relation": i.relation or "not-promised", "relation_label": RELATION_LABEL.get(i.relation or "not-promised"),
            "government": term.label if term else None,
            "promise": {"id": p.id, "title": p.title, "status": p.current.status.value if p.current else None} if p else None}


def changes(s: Session, code: str) -> list[dict]:
    """Major decisions, newest first, each set against the governing party's election promises."""
    rows = s.scalars(select(m.Instrument).where(m.Instrument.jurisdiction_code == code, m.Instrument.type == "decision")
                     .order_by(m.Instrument.passed_on.desc()))
    return [_change_dict(s, i) for i in rows]


def changes_for_promise(s: Session, p: m.Promise) -> list[dict]:
    if not p.source_ref:
        return []
    rows = s.scalars(select(m.Instrument).where(m.Instrument.promise_ref == p.source_ref, m.Instrument.type == "decision")
                     .order_by(m.Instrument.passed_on.desc()))
    return [_change_dict(s, i) for i in rows]
