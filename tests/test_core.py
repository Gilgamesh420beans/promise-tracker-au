import datetime as dt
import os
import tempfile
from pathlib import Path

import pytest

TMP = os.environ["PT_DATA_DIR"]   # set in conftest.py

os.environ["PT_TODAY"] = "2026-12-01"

from sqlalchemy import select  # noqa: E402

from ptracker import models as m  # noqa: E402
from ptracker.db import SessionLocal, init_db  # noqa: E402
from ptracker.ingest.adapters import parse_sdmx_json  # noqa: E402
from ptracker.matching import detect_stance, match  # noqa: E402
from ptracker.pipeline import load_config, rescore_all, run_adapter  # noqa: E402
from ptracker.scoring import ScoringContext, band, score_source  # noqa: E402
from ptracker.seed import seed  # noqa: E402
from ptracker.status_rules import propose  # noqa: E402
from ptracker.timeline import Term, group, period_key  # noqa: E402

FIX = Path(__file__).parent / "fixtures"
TODAY = dt.date(2026, 12, 1)


@pytest.fixture(scope="module")
def s():
    init_db()
    sess = SessionLocal()
    seed(sess)
    sess.flush()
    rescore_all(sess, TODAY)
    sess.commit()
    yield sess
    sess.close()


# ---------------------------------------------------------------- scoring
def test_primary_legislation_scores_very_high():
    src = m.Source(kind=m.SourceKind.LEGISLATION, independence=m.Independence.INDEPENDENT, url="u", title="t",
                   has_date=True, links_to_data=True, method_explained=True)
    total, bd, flags = score_source(src, ScoringContext(independent_corroborations=2))
    assert total >= 95 and band(total) == "Very high" and not flags


def test_ministerial_release_is_capped_by_independence():
    src = m.Source(kind=m.SourceKind.MINISTERIAL_RELEASE, independence=m.Independence.MINISTER, url="u", title="t",
                   has_date=True, links_to_data=True)
    total, bd, _ = score_source(src, ScoringContext())
    assert bd["factors"]["I"] == 40 and total < 85


def test_property_interest_and_donation_flags_reduce_conflict_factor(s):
    outlet = s.get(m.Outlet, "newscorp-au")
    src = m.Source(kind=m.SourceKind.NEWS, independence=m.Independence.INDEPENDENT, url="u2", title="t",
                   outlet=outlet, published_at=dt.date(2026, 11, 1))
    ctx = ScoringContext(promise_topics=["housing"], promise_party_id="lib",
                         outlet_donations=[{"party_id": "lib", "financial_year": "2024-25"}], today=TODAY)
    total, bd, flags = score_source(src, ctx)
    assert {f["type"] for f in flags} == {"commercial_interest", "donation"}
    assert bd["factors"]["F"] == 50


def test_historical_interest_only_applies_in_its_window(s):
    nine = s.get(m.Outlet, "nine")
    ctx = ScoringContext(promise_topics=["housing"], today=TODAY)
    before = m.Source(kind=m.SourceKind.NEWS, independence=m.Independence.INDEPENDENT, url="a", title="t",
                      outlet=nine, published_at=dt.date(2025, 3, 1))
    after = m.Source(kind=m.SourceKind.NEWS, independence=m.Independence.INDEPENDENT, url="b", title="t",
                     outlet=nine, published_at=dt.date(2026, 3, 1))
    assert score_source(before, ctx)[2] and not score_source(after, ctx)[2]


def test_unreviewed_outlet_track_record_is_capped(s):
    src = m.Source(kind=m.SourceKind.NEWS, independence=m.Independence.INDEPENDENT, url="c", title="t",
                   outlet=s.get(m.Outlet, "abc"))
    assert score_source(src, ScoringContext())[1]["factors"]["H"] == 70


# ---------------------------------------------------------------- status rules
def _promise(**kw):
    p = m.Promise(id="x", jurisdiction_code="FED", party_id="alp", title="t", made_on=dt.date(2025, 6, 1), **kw)
    p.milestones, p.evidence, p.statuses = [], [], []
    p.term = None
    return p


def test_opposition_commitments_are_not_judged():
    p = _promise(deadline=dt.date(2025, 7, 1))
    assert propose(p, TODAY).status == m.Status.NOT_STARTED


def test_not_started_then_quietly_dropped():
    p = _promise(term_id=1)
    assert propose(p, dt.date(2025, 9, 1)).status == m.Status.NOT_STARTED
    assert propose(p, dt.date(2026, 9, 1)).status == m.Status.QUIETLY_DROPPED


def test_in_progress_then_stalled():
    p = _promise(term_id=1)
    p.milestones = [m.Milestone(type="introduced", date=dt.date(2025, 8, 1))]
    assert propose(p, dt.date(2025, 12, 1)).status == m.Status.IN_PROGRESS
    assert propose(p, dt.date(2026, 10, 1)).status == m.Status.STALLED


def test_broken_needs_strong_evidence_and_delivered_late_is_partial():
    p = _promise(deadline=dt.date(2026, 1, 1), term_id=1)
    prop = propose(p, dt.date(2026, 6, 1))
    assert prop.status == m.Status.BROKEN and prop.blocked
    p.milestones = [m.Milestone(type="commenced", date=dt.date(2026, 3, 1))]
    assert propose(p, dt.date(2026, 6, 1)).status == m.Status.PARTLY_DELIVERED


def test_cancellation_wins():
    p = _promise(term_id=1)
    src = m.Source(kind=m.SourceKind.MINISTERIAL_RELEASE, independence=m.Independence.MINISTER, url="z", title="t",
                   reliability=70)
    p.evidence = [m.EvidenceLink(source=src, source_id=1, layer=3, stance="cancellation", confirmed=True)]
    assert propose(p, TODAY).status == m.Status.CANCELLED


# ---------------------------------------------------------------- timeline
def test_period_keys():
    d = dt.date(2025, 8, 15)
    assert period_key(d, "fy")[0] == "FY2026"
    assert period_key(d, "quarter")[0] == "2025-Q3"
    assert period_key(d, "decade")[1] == "2020s"
    terms = [Term(1, "T1", dt.date(2022, 5, 23), dt.date(2025, 5, 13)), Term(2, "T2", dt.date(2025, 5, 13), None)]
    assert period_key(d, "term", terms)[1] == "T2"


def test_group_sorts_and_counts():
    items = [{"id": "a", "status": "Delivered", "made_on": dt.date(2025, 1, 1), "deadline": None},
             {"id": "b", "status": "Stalled", "made_on": dt.date(2025, 2, 1), "deadline": None},
             {"id": "c", "status": "Stalled", "made_on": dt.date(2026, 2, 1), "deadline": None}]
    g = group(items, "made_on", "year", sort="newest")
    assert list(g) == ["2026", "2025"] and g["2025"]["counts"] == {"Delivered": 1, "Stalled": 1}
    assert [i["id"] for i in g["2025"]["items"]] == ["b", "a"]


# ---------------------------------------------------------------- matching
def test_matching_and_stance(s):
    promises = list(s.scalars(select(m.Promise)))
    hits = match("Key Apprenticeship Program numbers for housing construction apprentices", m.SourceKind.NEWS, promises)
    assert hits[0].promise_id == "fed-alp-housing-apprentice-10k"
    assert not match("Cricket third test preview", m.SourceKind.NEWS, promises)
    assert detect_stance("The government will not proceed with the plan", m.SourceKind.MINISTERIAL_RELEASE) == "cancellation"


def test_sdmx_parser():
    import json
    recs = parse_sdmx_json(json.loads((FIX / "abs_sdmx.json").read_text()), "x")
    assert [r.value for r in recs] == [36100, 38950] and recs[0].date == dt.date(2026, 9, 1)


# ---------------------------------------------------------------- pipeline + API
def test_offline_pipeline_end_to_end(s):
    cfg = load_config(Path(__file__).parent.parent / "config" / "demo.toml")
    reports = {n: run_adapter(s, n, cfg[n], offline=True, fixture_dir=FIX, today=TODAY) for n in cfg}
    s.commit()
    assert all(not r.errors for r in reports.values()), {n: r.errors for n, r in reports.items()}
    assert reports["state_bills"].proposals == 1
    assert reports["donations"].donations == 20      # 17 federal (incl. one repeated receipt) + 3 QLD
    d = s.scalar(select(m.Donation).where(m.Donation.donor_outlet_id == "newscorp-au"))
    assert d.recipient_party_id == "lib"
    news = s.scalar(select(m.Source).where(m.Source.url.contains("fixture-apprentice-article")))
    link = s.scalar(select(m.EvidenceLink).where(m.EvidenceLink.source_id == news.id))
    assert link.stance == "contradicts" and any(f["type"] == "commercial_interest" for f in link.flags)
    assert not link.confirmed   # editor must confirm before it counts


def test_api(s):
    from fastapi.testclient import TestClient

    from ptracker.api import app
    c = TestClient(app)
    j = {x["code"]: x for x in c.get("/api/jurisdictions").json()}
    assert j["VIC"]["government"]["leader"] == "Jess Wilson"
    board = c.get("/api/jurisdictions/FED/board").json()
    assert sum(len(col["items"]) for col in board["columns"]) == 3   # 2 seeded + 1 imported (governing party)
    for zoom in ("month", "quarter", "fy", "year", "term", "decade"):
        assert c.get(f"/api/jurisdictions/FED/timeline?zoom={zoom}").status_code == 200
    p = c.get("/api/promises/fed-alp-housing-apprentice-10k").json()
    assert p["needs_primary_source"] is True and len(p["comparisons"]) == 2
    assert c.get("/api/review/proposals", headers={"x-editor-token": "bad", "x-editor-name": "x"}).status_code == 403
    props = c.get("/api/review/proposals", headers={"x-editor-token": "change-me", "x-editor-name": "Ed"}).json()
    r = c.post(f"/api/review/proposals/{props[0]['id']}", json={"approve": True},
               headers={"x-editor-token": "change-me", "x-editor-name": "Ed"})
    assert r.json()["status"] == "In progress"
    assert c.post("/api/corrections", json={"target": "promise/x", "text": "typo"}).status_code == 201


# ---------------------------------------------------------------- donations
def test_donor_classifier():
    from ptracker.donors import branch_state, donor_kind, sector
    assert donor_kind("Jane Example") == "individual" and donor_kind("Acme Holdings Pty Ltd") == "organisation"
    assert donor_kind("Australian Electoral Commission") == "organisation"
    assert sector("Coastal Coal Resources Ltd") == "Mining & energy"
    assert sector("Example Construction Workers Union") == "Unions"
    assert sector("Bethany Smith") == "Individuals"            # 'bet' must not mean gambling
    assert sector("Cormack Foundation", "Other receipt") == "Party-linked entities"
    assert sector("Australian Electoral Commission", "Public funding") == "Public funding"
    assert branch_state("Liberal Party of Australia - NSW Division") == "NSW"
    assert branch_state("Liberal Party of Australia - Federal Secretariat") is None
    assert branch_state("Liberal National Party of Queensland") == "QLD"


def test_donations_summary(s):
    from ptracker.queries import donations_summary
    fed = donations_summary(s, "FED")
    lib = next(p for p in fed["parties"] if p["party"] == "lib")["years"]["2024-25"]
    assert lib["total_reported"] == 2500000 + 900000
    assert lib["itemised"] == 150000 + 900000 + 30000 * 2 + 25000 + 40000
    assert lib["undisclosed"] == lib["total_reported"] - lib["itemised"]
    assert lib["individuals"] == {"count": 1, "amount": 60000}          # counted, never named
    alp = next(p for p in fed["parties"] if p["party"] == "alp")["years"]["2024-25"]
    assert alp["individuals"] == {"count": 1, "amount": 20000}           # public funding is not a person
    assert all("Sample" not in d["name"] for d in lib["top_donors"])
    lnp = next(p for p in fed["parties"] if p["party"] == "lnp")         # not mistaken for 'lib'
    assert lnp["years"]["2024-25"]["itemised"] == 60000
    nsw = donations_summary(s, "NSW")                                   # no NSW register: AEC branch data
    assert nsw["fallback"] and {p["party"] for p in nsw["parties"]} == {"alp", "lib"}
    qld = donations_summary(s, "QLD")                                   # QLD register loaded: used instead
    assert not qld["fallback"] and qld["source"].startswith("QLD")
    assert next(p for p in qld["parties"] if p["party"] == "lnp")["years"]["2024-25"]["undisclosed"] is None


# ---------------------------------------------------------------- automatic mode
def test_auto_review_confirms_strong_links_and_applies_status(s):
    from ptracker.auto_review import run as auto_run
    rep = auto_run(s, TODAY)
    s.commit()
    # the fixture VIC bail bill (legislation, match ~0.58) is linked and moves the promise on
    bail = s.get(m.Promise, "vic-lib-2026-2")
    assert bail.status == m.Status.IN_PROGRESS
    # silence is never published as a verdict automatically
    assert all(p.status != m.Status.QUIETLY_DROPPED for p in s.scalars(select(m.Promise)))
    # news alone can't downgrade a delivered promise
    assert s.get(m.Promise, "fed-alp-housing-apprentice-10k").status == m.Status.DELIVERED
    # Delivered statuses without an 85+ source are never applied automatically
    assert all(p.status != m.Status.BROKEN for p in s.scalars(select(m.Promise)))


def test_new_government_gets_grace_period(s):
    p = s.get(m.Promise, "vic-lib-2026-4")
    assert propose(p, dt.date(2027, 6, 1)).status == m.Status.NOT_STARTED   # < 12 months into the term
    assert propose(p, dt.date(2028, 1, 1)).status == m.Status.QUIETLY_DROPPED


def test_commitments_import(s):
    imported = list(s.scalars(select(m.Promise).where(m.Promise.source_ref.like("pbo-ecr-2025:%"))))
    assert {p.party_id for p in imported} == {"alp", "lib"}
    alp = next(p for p in imported if p.party_id == "alp")
    assert alp.term_id is not None and alp.cost_aud == 120.5e6     # governing party -> on the board
    assert next(p for p in imported if p.party_id == "lib").term_id is None


def test_corrections_pin_status_and_unlink(s, tmp_path, monkeypatch):
    from ptracker import corrections as corr
    from ptracker.auto_review import run as auto_run
    link = next(l for l in s.scalars(select(m.EvidenceLink)) if l.confirmed and l.promise_id == "vic-lib-2026-2")
    f = tmp_path / "corrections.csv"
    f.write_text("promise_id,action,value,note\n"
                 f"vic-lib-2026-2,unlink,{link.source.url},Bill is about a different scheme\n"
                 "vic-lib-2026-3,status,In progress,Funded in budget paper 3\n")
    real_load = corr.load
    monkeypatch.setattr(corr, "load", lambda path=f: real_load(path))
    auto_run(s, TODAY)
    s.flush()
    assert link.confirmed is False and link.confirmed_by == "correction"
    pinned = s.get(m.Promise, "vic-lib-2026-3")
    assert pinned.status == m.Status.IN_PROGRESS and pinned.current.reason.startswith("Correction:")
    auto_run(s, TODAY)        # a second run neither re-links nor changes the pinned status
    s.flush()
    assert link.confirmed is False and pinned.status == m.Status.IN_PROGRESS
    s.rollback()


def test_corrections_need_a_note(tmp_path):
    from ptracker import corrections as corr
    f = tmp_path / "c.csv"
    f.write_text("promise_id,action,value,note\nx,status,Delivered,\n")
    with pytest.raises(ValueError):
        corr.load(f)


def test_state_promises_from_repo_csv(tmp_path):
    from ptracker.ingest.adapters import REGISTRY
    from ptracker.ingest.base import Fetcher
    csv_path = tmp_path / "vic.csv"
    csv_path.write_text("Party,Promise,ID,Portfolio,Cost,Source\n"
                        "Liberal,Build a test road,1,Transport,5000000,https://example.org/policy.pdf\n")
    a = REGISTRY["commitments"]({"tables": [{"path": str(csv_path), "jurisdiction": "VIC",
                                             "made_on": "2026-11-28", "id_prefix": "vic-2026",
                                             "columns": {"title": "Promise"}}]},
                                Fetcher("commitments", offline=False))
    rec = a.run().promises[0]
    assert rec.title == "Build a test road" and rec.source_url == "https://example.org/policy.pdf"


def test_state_promise_lists_import_with_sourced_status(tmp_path):
    from sqlalchemy.orm import Session
    from ptracker.db import make_engine
    from ptracker.ingest.adapters import REGISTRY
    from ptracker.ingest.base import Fetcher
    from ptracker.pipeline import import_promises
    import tomllib
    cfg = tomllib.load(open(Path(__file__).parent.parent / "config" / "sources.toml", "rb"))["commitments"]
    batch = REGISTRY["commitments"](cfg, Fetcher("commitments", offline=False)).run()
    assert len(batch.promises) >= 25 and {r.jurisdiction for r in batch.promises} >= {"NSW", "QLD", "WA", "SA", "TAS", "ACT", "NT"}
    assert all(r.source_url.startswith("http") for r in batch.promises)
    assert all(r.status_source for r in batch.promises if r.status)   # never a status without a source
    eng = make_engine(f"sqlite:///{tmp_path}/imp.db")
    init_db(eng)
    with Session(eng) as sess:
        seed(sess)
        sess.flush()
        assert import_promises(sess, batch.promises) == len(batch.promises)
        sess.flush()
        nt = sess.scalar(select(m.Promise).where(m.Promise.source_ref == "nt-2024:declans-law"))
        assert nt.party_id == "clp" and nt.status == m.Status.DELIVERED and nt.term_id is not None
        assert nt.current.reason.startswith("Initial research:") and nt.current.evidence_source_ids
        link = sess.scalar(select(m.EvidenceLink).where(m.EvidenceLink.promise_id == nt.id))
        assert link.confirmed and link.source.kind == m.SourceKind.NEWS
        act = sess.scalar(select(m.Promise).where(m.Promise.source_ref == "act-2024:school-meals"))
        assert act.status == m.Status.IN_PROGRESS and "government's own statement" in act.current.reason
        assert import_promises(sess, batch.promises) == 0     # imported once only


def test_rules_never_step_back_without_strong_evidence(tmp_path):
    from sqlalchemy.orm import Session
    from ptracker.auto_review import AutoReport, apply_proposals
    from ptracker.db import make_engine
    eng = make_engine(f"sqlite:///{tmp_path}/back.db")
    init_db(eng)
    with Session(eng) as sess:
        seed(sess)
        sess.flush()
        p = sess.get(m.Promise, "vic-lib-2026-2")
        p.statuses.append(m.StatusChange(status=m.Status.IN_PROGRESS, effective_from=dt.date(2026, 12, 1),
                                         reason="Initial research", approved_by="initial research (sourced)"))
        sess.add(m.StatusProposal(promise_id=p.id, current_status=m.Status.IN_PROGRESS,
                                  proposed_status=m.Status.NOT_STARTED, reason="No bill recorded", evidence_source_ids=[]))
        sess.flush()
        rep = AutoReport()
        apply_proposals(sess, rep, dt.date(2026, 12, 5))
        assert rep.proposals_applied == 0 and p.status == m.Status.IN_PROGRESS


def test_history_adds_past_governments_once(tmp_path):
    from sqlalchemy.orm import Session
    from ptracker import history
    from ptracker.db import make_engine
    eng = make_engine(f"sqlite:///{tmp_path}/hist.db")
    init_db(eng)
    with Session(eng) as sess:
        seed(sess)
        sess.flush()
        assert history.sync(sess) >= 25
        assert history.sync(sess) == 0
        fed = history.governments(sess, "FED", dt.date(2026, 12, 5))
        assert fed[0]["start"] <= dt.date(2006, 12, 5) and fed[-1]["current"]
        for code in ("FED", "NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT"):
            g = history.governments(sess, code, dt.date(2026, 12, 5))
            assert g[0]["start"] <= dt.date(2016, 12, 5), code
            for a, b in zip(g, g[1:]):            # no gaps or overlaps between consecutive governments
                assert a["end"] == b["start"], (code, a["label"], b["label"])


def test_past_state_promises_land_on_the_right_ended_term(tmp_path):
    """Each row of the past-state list names its own jurisdiction and date, and is kept out of
    the current government's lists."""
    from sqlalchemy.orm import Session
    from ptracker import history
    from ptracker.db import make_engine
    from ptracker.pipeline import load_config, run_adapter
    from ptracker.queries import promise_dict
    eng = make_engine(f"sqlite:///{tmp_path}/sh.db")
    init_db(eng)
    cfg = load_config()["commitments"]
    cfg = {**cfg, "tables": [t for t in cfg["tables"] if "states-history" in t.get("path", "")]}
    with Session(eng) as sess:
        seed(sess)
        sess.flush()
        history.sync(sess)
        run_adapter(sess, "commitments", cfg, offline=False, today=dt.date(2026, 12, 6))
        ps = list(sess.scalars(select(m.Promise).where(m.Promise.source_ref.like("states-history%"))))
        assert len(ps) >= 14 and {p.jurisdiction_code for p in ps} >= {"NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT"}
        for p in ps:
            assert p.term is not None and p.term.jurisdiction_code == p.jurisdiction_code, p.title
            assert p.term.sworn_in <= p.made_on + dt.timedelta(days=150), p.title
            assert any(c.reason.startswith("Initial research") for c in p.statuses), p.title
        ended = [p for p in ps if p.term.ended is not None]
        assert ended and all(promise_dict(p, dt.date(2026, 12, 6))["past_government"] for p in ended)
        assert not any(promise_dict(p, dt.date(2026, 12, 6))["in_government"] for p in ended)


def test_upcoming_lists_open_bills_and_future_changes_only(tmp_path):
    from sqlalchemy.orm import Session
    from ptracker.db import make_engine
    from ptracker.queries import upcoming
    eng = make_engine(f"sqlite:///{tmp_path}/up.db")
    init_db(eng)
    with Session(eng) as sess:
        seed(sess)
        sess.flush()
        rep = run_adapter(sess, "upcoming", load_config()["upcoming"], offline=False, today=dt.date(2026, 12, 6))
        assert rep.instruments >= 6 and not rep.errors
        today = dt.date(2026, 12, 6)
        qld = upcoming(sess, "QLD", today)
        assert any(i["kind"] == "bill" and not i["passed"] for i in qld)
        assert all(i["starts_on"] is None or i["starts_on"] > today for i in qld)
        sess.add(m.Instrument(jurisdiction_code="FED", type="bill", external_id="x", title="Old bill", stage="Act"))
        sess.add(m.Instrument(jurisdiction_code="FED", type="change", external_id="y", title="Started",
                              starts_on=dt.date(2026, 1, 1)))
        sess.flush()
        titles = [i["title"] for i in upcoming(sess, "FED", today)]
        assert "Old bill" not in titles and "Started" not in titles and titles
        # once a listed change's start date passes it drops off by itself
        assert len(upcoming(sess, "QLD", dt.date(2027, 2, 2))) < len(qld)


def test_major_changes_link_to_promises_and_governments(tmp_path):
    from sqlalchemy.orm import Session
    from ptracker import history
    from ptracker.db import make_engine
    from ptracker.queries import changes, changes_for_promise
    eng = make_engine(f"sqlite:///{tmp_path}/ch.db")
    init_db(eng)
    cfg = load_config()
    with Session(eng) as sess:
        seed(sess)
        sess.flush()
        history.sync(sess)
        run_adapter(sess, "commitments", cfg["commitments"], offline=False, today=dt.date(2026, 12, 6))
        rep = run_adapter(sess, "changes", cfg["changes"], offline=False, today=dt.date(2026, 12, 6))
        assert not rep.errors
        qld = changes(sess, "QLD")
        assert [c["date"] for c in qld] == sorted((c["date"] for c in qld), reverse=True)
        stadium = next(c for c in qld if "Victoria Park" in c["title"])
        assert stadium["relation"] == "breaks" and stadium["promise"] and stadium["government"] == "Crisafulli LNP Government"
        # every change that names a promise must find it
        for code in ("QLD", "VIC", "FED"):
            for c in changes(sess, code):
                assert c["relation"] == "not-promised" or c["promise"], c["title"]
        p = sess.scalar(select(m.Promise).where(m.Promise.source_ref == "qld-2024:no-new-stadium"))
        assert changes_for_promise(sess, p)[0]["relation"] == "breaks"
        # Victoria's 2026 promises go to the new Wilson government, not the outgoing Labor term
        vic = list(sess.scalars(select(m.Promise).where(m.Promise.source_ref.like("vic-2026:%"))))
        assert vic and all(v.term.label.startswith("Wilson") for v in vic)


def test_reddit_leads_keep_only_allowed_article_links(monkeypatch):
    from ptracker.ingest.adapters import RedditLeads
    from ptracker.ingest.base import Fetcher
    cfg = {**load_config()["reddit_leads"], "subreddits": ["auspol"]}
    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    b = RedditLeads(cfg, Fetcher("reddit_leads", offline=True, fixture_dir=FIX)).run()
    assert not b.sources and "not set" in b.errors[0]          # no API app: skipped, clearly reported
    monkeypatch.setenv("REDDIT_CLIENT_ID", "x")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "y")
    b = RedditLeads(cfg, Fetcher("reddit_leads", offline=True, fixture_dir=FIX)).run()
    urls = [s.url for s in b.sources]
    assert urls == ["https://www.brisbanetimes.com.au/politics/queensland/example.html", "https://www.qao.qld.gov.au/reports/x"]
    assert b.sources[1].kind.value == "audit" and b.sources[1].independence.value == "independent"
