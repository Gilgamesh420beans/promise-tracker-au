"""The AI steps of each update, in order. Each step is safe to stop half-way (spending limit) and resume.

1. issues            load the issue list; add new issues once coverage of them keeps growing
2. tag_promises      give every promise 1-3 issues and search phrases (once per promise)
3. read_sources      read each new article/release once: which promise, what it says, tone toward each
                     party, cause-and-effect claims, misleading framing, and (during campaigns) new promises
4. grade claims      a second, independent check of each claim + peer context, then the grading rules
5. campaign          publish campaign promises that are specific and confirmed by the party or 2+ outlets
6. comparisons       search for evaluated policies elsewhere; keep only those a checker confirms
7. link_new_terms    after an election, attach the winner's campaign promises to the new government
"""
from __future__ import annotations

import datetime as dt
import logging
import re
import tomllib
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from ..context import check as context_check
from ..context import indicators as load_indicators
from ..matching import match, tokens
from . import tasks as T
from .checks import Masker, article_text, quote_in, short
from .grading import grade
from .llm import AI, OverBudget

log = logging.getLogger("ptracker.ai")
ROOT = Path(__file__).resolve().parents[2]
READ_KINDS = {m.SourceKind.NEWS, m.SourceKind.OPINION, m.SourceKind.ANALYSIS, m.SourceKind.MINISTERIAL_RELEASE,
              m.SourceKind.PARTY, m.SourceKind.AUDIT}
STANCE = {"progress": "supports", "delivered_claim": "supports", "setback": "contradicts",
          "cancellation": "cancellation", "government_claim": "context", "mention": "context",
          "promise_made": "context"}
PARTY_OWN = {m.SourceKind.PARTY, m.SourceKind.MINISTERIAL_RELEASE}
AUTHOR = "automatic rules (AI reading)"


@dataclass
class AiReport:
    tagged: int = 0
    read: int = 0
    links: int = 0
    unlinked: int = 0
    claims: int = 0
    dropped_quotes: int = 0
    candidates: int = 0
    published: int = 0
    comparisons: int = 0
    new_issues: list[str] = field(default_factory=list)
    stopped: str | None = None


def _toml(name: str) -> dict:
    import os
    override = os.environ.get("PT_" + name.split(".")[0].upper() + "_FILE")   # e.g. PT_ELECTIONS_FILE for tests
    with open(override or ROOT / "config" / name, "rb") as fh:
        return tomllib.load(fh)


# ------------------------------------------------------------------ 1. issues
def ensure_issues(s: Session) -> list[m.Issue]:
    for it in _toml("issues.toml").get("issue", []):
        row = s.get(m.Issue, it["id"])
        if row is None:
            s.add(m.Issue(id=it["id"], name=it["name"], description=it.get("description")))
        else:
            row.name, row.description = it["name"], it.get("description")
    s.flush()
    return list(s.scalars(select(m.Issue)))


def _slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:40]


def discover_issues(s: Session, today: dt.date, min_sources: int = 15, min_outlets: int = 3,
                    min_days: int = 14) -> list[str]:
    """A topic the AI keeps flagging as 'not in the list' becomes an issue once coverage is broad and lasting."""
    seen: dict[str, list[m.SourceReading]] = defaultdict(list)
    since = today - dt.timedelta(days=90)
    for r in s.scalars(select(m.SourceReading).where(m.SourceReading.new_issue.is_not(None))):
        if r.created_at.date() >= since:
            seen[r.new_issue.strip().lower()].append(r)
    added = []
    for name, rows in seen.items():
        outlets = {r.source.outlet_id or r.source.publisher for r in rows}
        dates = [r.source.published_at or r.created_at.date() for r in rows]
        if len(rows) >= min_sources and len(outlets) >= min_outlets and (max(dates) - min(dates)).days >= min_days:
            iid = _slug(name)
            if iid and s.get(m.Issue, iid) is None:
                s.add(m.Issue(id=iid, name=name[:1].upper() + name[1:], origin="automatic",
                              description=f"Added automatically: raised in {len(rows)} sources from {len(outlets)} outlets."))
                added.append(iid)
    s.flush()
    return added


# ------------------------------------------------------------------ 2. tag promises
def fallback_tags(s: Session) -> int:
    """Without the AI: tag by matching words from each issue's name and description (rough, but better than none)."""
    issues = list(s.scalars(select(m.Issue)))
    generic = {"public", "service", "governm", "local", "other", "support", "relief", "income", "reform", "plannin",
               "first", "relatio", "assets", "sector", "rights", "land", "anti"}
    stems = {i.id: {w[:7] for w in re.findall(r"[a-z]{4,}", f"{i.name} {i.description or ''}".lower())} - generic
             for i in issues}
    n = 0
    for p in s.scalars(select(m.Promise)):
        if p.issues:
            continue
        words = {w[:7] for w in re.findall(r"[a-z]{4,}", f"{p.title} {p.portfolio or ''} {' '.join(p.topics or [])}".lower())}
        hits = sorted(((len(words & st), iid) for iid, st in stems.items() if words & st), reverse=True)
        if hits:
            p.issues = [iid for score, iid in hits[:2] if score >= max(1, hits[0][0] - 1)]
            n += 1
    return n



def tag_promises(ai: AI, s: Session, rep: AiReport) -> None:
    issue_ids = [i.id for i in s.scalars(select(m.Issue))]
    tool = T.tag_promise_tool(issue_ids)
    for p in s.scalars(select(m.Promise)):
        if p.issues:
            continue
        out = ai.structured("tag_promise", tool, T.SYSTEM, T.tag_promise_prompt(p.title, p.portfolio,
                                                                                p.jurisdiction_code), key=p.id,
                            max_tokens=500)
        p.issues = [i for i in out.get("issues", []) if i in issue_ids][:3]
        kws = [k.strip() for k in out.get("keywords", []) if 3 <= len(k.strip()) <= 60]
        p.keywords = list(dict.fromkeys((p.keywords or []) + kws))[:12]
        if out.get("specific") is False and p.origin == "campaign coverage":
            p.is_aspiration = True
        rep.tagged += 1


# ------------------------------------------------------------------ 3. read sources
def active_campaigns(today: dt.date) -> dict[str, dict]:
    out = {}
    for e in _toml("elections.toml").get("election", []):
        called, poll = dt.date.fromisoformat(e["called"]), dt.date.fromisoformat(e["polling_day"])
        if called - dt.timedelta(days=7) <= today <= poll + dt.timedelta(days=3):
            out[e["jurisdiction"]] = e
    return out


def masker_for(s: Session, seed: int) -> Masker:
    parties = {p.id: (p.aliases or []) + [p.name, p.short] for p in s.scalars(select(m.Party))}
    people = {x.name: x.party_id for x in s.scalars(select(m.Person)) if x.party_id}
    return Masker(parties, people, seed=seed, party_names={p.id: p.short for p in s.scalars(select(m.Party))})


def source_text(src: m.Source, fetcher, cfg: dict) -> tuple[str, str]:
    """Full article text if we can get it, else the feed summary. Text is used once and not published."""
    if fetcher is not None and cfg.get("fetch_full_text", True) and src.url.startswith("http"):
        try:
            raw = fetcher.get(src.url)
            if raw:
                body = article_text(raw)
                if len(body) >= 500:
                    return f"{src.title}\n\n{body}"[: cfg.get("max_chars", 9000)], "full"
        except Exception as e:   # paywall, timeout: fall back to the summary
            log.info("full text unavailable for %s: %s", src.url, e)
    return f"{src.title}. {src.feed_excerpt or ''}", "summary"


def shortlist(s: Session, src: m.Source, text: str, promises: list[m.Promise], limit: int = 6) -> list[m.Promise]:
    existing = {e.promise_id for e in s.scalars(select(m.EvidenceLink).where(m.EvidenceLink.source_id == src.id))}
    scored = match(text, src.kind, promises, src.jurisdiction, threshold=0.2)
    ids = list(dict.fromkeys(list(existing) + [x.promise_id for x in scored]))[:limit]
    return [s.get(m.Promise, i) for i in ids]


def read_sources(ai: AI, s: Session, rep: AiReport, today: dt.date, fetcher=None) -> None:
    cfg = ai.cfg
    issue_ids = [i.id for i in s.scalars(select(m.Issue))]
    ind = load_indicators()
    campaigns = active_campaigns(today)
    promises = list(s.scalars(select(m.Promise)))
    done = set(s.scalars(select(m.SourceReading.source_id)))
    todo = [x for x in s.scalars(select(m.Source).where(m.Source.kind.in_(READ_KINDS))
                                 .order_by(m.Source.published_at.desc().nulls_last())) if x.id not in done]
    for src in todo[: int(cfg.get("max_articles_per_run", 600))]:
        campaign = (src.jurisdiction in campaigns) or (src.jurisdiction is None and len(campaigns) == 1)
        text, read_from = source_text(src, fetcher, cfg)
        cands = shortlist(s, src, text, promises)
        if not cands and not campaign:
            continue   # not about anything we track: not worth a call
        mk = masker_for(s, seed=src.id)
        masked = mk.mask(text)
        tool = T.read_article_tool(list(ind), issue_ids, campaign)
        out = ai.structured("read_article", tool, T.SYSTEM, T.read_article_prompt(
            kind=src.kind.value, jurisdiction=src.jurisdiction, promises=[(p.id, mk.mask(p.title)) for p in cands],
            text=masked, read_from=read_from, campaign=campaign), key=src.url, max_tokens=2500,
            labels={pid: lab for lab, pid in mk.labels.items()})
        rep.read += 1
        reading = m.SourceReading(source_id=src.id, read_from=read_from, model=cfg["model"],
                                  prompt_version=str(cfg.get("prompt_version", "1")))
        s.add(reading)
        dropped = 0

        def verified(item) -> str | None:
            nonlocal dropped
            q = item.get("quote", "")
            if not quote_in(q, masked):
                dropped += 1
                return None
            return mk.unmask(q, text) or q

        # -- which promise, and what it says about it
        cand_ids = {p.id for p in cands}
        for a in out.get("about_promises", []):
            pid = a.get("promise_id")
            if pid not in cand_ids:
                continue
            link = s.scalar(select(m.EvidenceLink).where(m.EvidenceLink.promise_id == pid,
                                                         m.EvidenceLink.source_id == src.id))
            if a.get("relation") == "not_about":
                if link is not None and link.confirmed_by not in ("correction",):
                    link.confirmed, link.match_score, link.relation = False, 0.0, "not_about"
                    rep.unlinked += 1
                continue
            q = verified(a)
            if q is None:
                continue
            if link is None:
                link = m.EvidenceLink(promise_id=pid, source_id=src.id,
                                      layer=1 if src.kind == m.SourceKind.LEGISLATION else
                                      2 if src.kind in (m.SourceKind.OFFICIAL_DATA, m.SourceKind.AUDIT) else 3,
                                      confirmed=False)
                s.add(link)
            link.relation = a["relation"]
            link.stance = STANCE.get(a["relation"], "context")
            link.match_score = max(link.match_score or 0, 0.9)
            link.ai_summary = mk.relabel(short(a.get("summary", ""), 30))
            link.ai_quote = short(q, 40)
            link.figures = a.get("figures", [])[:6]
            rep.links += 1

        # -- tone toward each party (for the coverage tracker)
        reading.tones = [{"party_id": mk.party(t.get("party")), "tone": t.get("tone"),
                          "basis": mk.relabel(short(t.get("basis", ""), 20))}
                         for t in out.get("tone", []) if mk.party(t.get("party"))]
        # -- misleading framing (quote required)
        framing = []
        for f in out.get("framing", []):
            q = verified(f)
            if q and f.get("type") in T.FRAMING:
                framing.append({"type": f["type"], "quote": short(q, 30), "note": mk.relabel(short(f.get("note", ""), 25))})
        reading.framing = framing
        reading.issues = [i for i in out.get("issues", []) if i in issue_ids][:3]
        ni = (out.get("new_issue") or "").strip()
        reading.new_issue = ni[:80] if ni and _slug(ni) not in issue_ids else None
        s.flush()

        # -- cause-and-effect claims: checked again, put in context, graded
        for c in out.get("claims", []):
            q = verified(c)
            if q is None:
                continue
            pid = c.get("promise_id") if c.get("promise_id") in cand_ids else None
            chk = ai.structured("check_claim", T.check_claim_tool(), T.SYSTEM,
                                T.check_claim_prompt(c.get("text", ""), c.get("quote", ""), masked),
                                key=f"{src.url}#{c.get('quote', '')[:40]}", model=cfg.get("checker_model"),
                                max_tokens=400)
            ctx = context_check(s, c.get("indicator"), src.published_at or today, ind=ind) if c.get("indicator") else None
            g, note = grade(c.get("evidence_cited", "none"), chk.get("evidence"), ctx)
            if g is None:
                dropped += 1
                continue
            s.add(m.Claim(source_id=src.id, promise_id=pid, party_id=mk.party(c.get("party")),
                          text=mk.relabel(short(c.get("text", ""), 35)), quote=short(q, 40),
                          claim_type=c.get("type", "causal"), direction=c.get("direction", "neutral"),
                          evidence_cited=c.get("evidence_cited", "none"),
                          evidence_ref=(c.get("evidence_ref") or None) and mk.relabel(c["evidence_ref"][:300]),
                          indicator=c.get("indicator"), checker_evidence=chk.get("evidence"),
                          checker_note=mk.relabel(short(chk.get("note", ""), 35)), context_note=note, grade=g))
            rep.claims += 1

        # -- campaign promises
        if campaign:
            for cp in out.get("campaign_promises", []):
                q = verified(cp)
                party = mk.party(cp.get("party"))
                if q is None or party is None:
                    continue
                jur = src.jurisdiction or next(iter(campaigns))
                add_sighting(s, jur, campaigns[jur]["id"], party, cp, src, q, mk, today)
                rep.candidates += 1
        reading.rejected = dropped
        rep.dropped_quotes += dropped
        s.flush()


# ------------------------------------------------------------------ 5. campaign promises
def _similar(a: str, b: str, cutoff: float = 0.6) -> bool:
    ta, tb = tokens(a), tokens(b)
    return bool(ta and tb) and len(ta & tb) / min(len(ta), len(tb)) >= cutoff


def add_sighting(s: Session, jur: str, election: str, party: str, cp: dict, src: m.Source, quote: str, mk: Masker,
                 today: dt.date) -> None:
    title = mk.relabel(short(cp.get("title", ""), 25)).rstrip("…")
    existing = next((p for p in s.scalars(select(m.Promise).where(m.Promise.jurisdiction_code == jur,
                                                                  m.Promise.party_id == party))
                     if _similar(p.title, title)), None)
    sighting = {"source_id": src.id, "outlet": src.outlet_id or src.publisher, "kind": src.kind.value,
                "quote": short(quote, 30), "date": (src.published_at or today).isoformat(), "url": src.url}
    if existing is not None:   # already tracked: this source is more evidence the promise was made
        if not s.scalar(select(m.EvidenceLink).where(m.EvidenceLink.promise_id == existing.id,
                                                     m.EvidenceLink.source_id == src.id)):
            s.add(m.EvidenceLink(promise_id=existing.id, source_id=src.id, layer=3, stance="context",
                                 relation="promise_made", match_score=0.9, ai_quote=sighting["quote"]))
        return
    cand = next((c for c in s.scalars(select(m.CampaignCandidate).where(
        m.CampaignCandidate.jurisdiction_code == jur, m.CampaignCandidate.party_id == party,
        m.CampaignCandidate.promise_id.is_(None))) if _similar(c.title, title)), None)
    if cand is None:
        cand = m.CampaignCandidate(jurisdiction_code=jur, election=election, party_id=party, title=title,
                                   specific=bool(cp.get("specific")), cost_aud=cp.get("cost_aud"),
                                   deadline=cp.get("deadline"), target=cp.get("target"), portfolio=cp.get("portfolio"),
                                   issues=cp.get("issues", [])[:3], sightings=[], first_seen=src.published_at or today)
        s.add(cand)
    if all(x["source_id"] != src.id for x in cand.sightings):
        cand.sightings = cand.sightings + [sighting]
        cand.specific = cand.specific or bool(cp.get("specific"))
    s.flush()


def ready_to_publish(c: m.CampaignCandidate) -> tuple[bool, str]:
    """Specific, and either the party's own words or two independent outlets."""
    if not c.specific:
        return False, "not specific"
    own = [x for x in c.sightings if x["kind"] in {k.value for k in PARTY_OWN}]
    outlets = {x["outlet"] for x in c.sightings if x["kind"] not in {k.value for k in PARTY_OWN}}
    if own:
        return True, "announced in the party's own release"
    if len(outlets) >= 2:
        return True, f"reported by {len(outlets)} separate outlets"
    return False, "needs the party's own release or a second outlet"


def publish_candidates(s: Session, rep: AiReport) -> None:
    from ..pipeline import _slug as pslug
    for c in s.scalars(select(m.CampaignCandidate).where(m.CampaignCandidate.promise_id.is_(None))):
        ok, why = ready_to_publish(c)
        if not ok:
            continue
        pid = f"{c.jurisdiction_code.lower()}-{c.party_id}-{pslug(c.title)}"
        if s.get(m.Promise, pid):
            pid = f"{pid}-{c.id}"
        own = next((x for x in c.sightings if x["kind"] in {k.value for k in PARTY_OWN}), c.sightings[0])
        made = min(dt.date.fromisoformat(x["date"]) for x in c.sightings)
        p = m.Promise(id=pid, jurisdiction_code=c.jurisdiction_code, party_id=c.party_id, title=c.title,
                      made_on=made, made_at_url=own["url"], portfolio=c.portfolio, cost_aud=c.cost_aud,
                      target_metric=c.target, made_in_government=False, issues=c.issues, keywords=[c.title],
                      quote=short(own["quote"], 15), origin="campaign coverage")
        p.statuses.append(m.StatusChange(status=m.Status.NOT_STARTED, effective_from=made, approved_by=AUTHOR,
                                         reason=f"Campaign promise found automatically: {why}.",
                                         evidence_source_ids=[x["source_id"] for x in c.sightings]))
        s.add(p)
        s.flush()
        for x in c.sightings:
            s.add(m.EvidenceLink(promise_id=p.id, source_id=x["source_id"], layer=3, stance="context",
                                 relation="promise_made", match_score=0.95, confirmed=True, confirmed_by=AUTHOR,
                                 ai_quote=x["quote"]))
        c.promise_id = p.id
        rep.published += 1
    s.flush()


def link_new_terms(s: Session) -> int:
    """After an election, the winning party's campaign promises join the new government's board."""
    n = 0
    for t in s.scalars(select(m.GovernmentTerm).where(m.GovernmentTerm.ended.is_(None))):
        for p in s.scalars(select(m.Promise).where(m.Promise.jurisdiction_code == t.jurisdiction_code,
                                                   m.Promise.party_id == t.party_id, m.Promise.term_id.is_(None))):
            if t.sworn_in - dt.timedelta(days=150) <= p.made_on <= t.sworn_in:
                p.term_id = t.id
                n += 1
    s.flush()
    return n


# ------------------------------------------------------------------ 6. comparisons
def find_comparisons(ai: AI, s: Session, rep: AiReport) -> None:
    budget = int(ai.cfg.get("max_comparison_searches_per_run", 20))
    targets = [p for p in s.scalars(select(m.Promise).where(m.Promise.term_id.is_not(None)))
               if not p.comparisons and not p.is_aspiration]
    for p in targets:
        if ai.searches + 3 > budget:
            break
        detail = f"Portfolio: {p.portfolio}." if p.portfolio else ""
        res = ai.research("comparisons", "You find evaluations of public policies. Cite every finding.",
                          T.comparison_research_prompt(p.title, p.jurisdiction_code, detail), key=p.id, max_uses=3)
        if not res.citations:
            continue
        out = ai.structured("extract_comparisons", T.comparison_extract_tool(), T.SYSTEM,
                            T.comparison_extract_prompt(p.title, res.text, res.citations), key=p.id, max_tokens=1500)
        cited = {c["url"]: c for c in res.citations}
        for c in out.get("comparisons", [])[:3]:
            src_cite = cited.get(c.get("url"))
            # the passage must be one the search really returned, not the model's paraphrase
            if not src_cite or not quote_in(c.get("cited_text", "")[:300], src_cite.get("cited_text", "")):
                continue
            chk = ai.structured("check_comparison", T.check_comparison_tool(), T.SYSTEM,
                                T.check_comparison_prompt(p.title, c), key=f"{p.id}#{c['url']}",
                                model=ai.cfg.get("checker_model"), max_tokens=300)
            if not (chk.get("passage_supports_finding") and chk.get("verdict_fair") and chk.get("design_similar")):
                continue
            src = s.scalar(select(m.Source).where(m.Source.url == c["url"]))
            if src is None:
                src = m.Source(kind=m.SourceKind.INTL_EVALUATION, independence=m.Independence.INDEPENDENT,
                               url=c["url"], title=(src_cite.get("title") or c["policy_name"])[:500],
                               publisher=re.sub(r"^www\.", "", c["url"].split("/")[2]) if "//" in c["url"] else None,
                               adapter="comparisons", method_explained=True, links_to_data=True)
                s.add(src)
                s.flush()
            s.add(m.IntlComparison(promise_id=p.id, country=c["place"], policy_name=c["policy_name"][:200],
                                   years=c["years"][:40], still_running=bool(c.get("still_running")),
                                   similarity=c["similarity"], similarity_notes=short(c["similarity_notes"], 35),
                                   what_happened=short(c["what_happened"], 45), verdict=c["verdict"],
                                   key_difference=short(c["key_difference"], 35), source_id=src.id,
                                   scope=c.get("scope", "international"), origin="automatic",
                                   cited_text=short(c["cited_text"], 40), checker_note=short(chk.get("note", ""), 35)))
            rep.comparisons += 1
        s.flush()


# ------------------------------------------------------------------ all
def run(s: Session, today: dt.date, fetcher=None, ai: AI | None = None) -> AiReport:
    rep = AiReport()
    ensure_issues(s)
    ai = ai or AI.from_env(s)
    if not ai.available():
        rep.stopped = "no API key: AI steps skipped"
        rep.tagged = fallback_tags(s)
        link_new_terms(s)
        return rep
    try:
        tag_promises(ai, s, rep)
        read_sources(ai, s, rep, today, fetcher)
        publish_candidates(s, rep)
        tag_promises(ai, s, rep)          # newly published campaign promises
        find_comparisons(ai, s, rep)
    except OverBudget as e:
        rep.stopped = f"spending limit reached ({e}); the rest waits for the next run"
        publish_candidates(s, rep)
    fallback_tags(s)   # anything the AI couldn't get to this run
    rep.new_issues = discover_issues(s, today)
    link_new_terms(s)
    s.flush()
    log.info(ai.summary())
    return rep
