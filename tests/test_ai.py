"""AI-assisted reading: tested with canned model answers (no API key, no cost)."""
import datetime as dt
import json
import os
import shutil
import tempfile
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from ptracker import models as m
from ptracker.ai import run as airun
from ptracker.ai.checks import Masker, article_text, quote_in, unmask_quote
from ptracker.ai.grading import grade
from ptracker.ai.llm import AI, FakeBackend, OverBudget, load_settings
from ptracker.context import check as context_check
from ptracker.db import init_db, make_engine
from ptracker.pipeline import load_config, run_adapter
from ptracker.seed import seed

FIX = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).parent.parent
TODAY = dt.date(2026, 12, 4)


@pytest.fixture(scope="module")
def s():
    os.environ["PT_ELECTIONS_FILE"] = str(FIX / "elections_demo.toml")
    eng = make_engine(f"sqlite:///{tempfile.mkdtemp()}/ai.db")
    init_db(eng)
    sess = Session(eng)
    seed(sess)
    sess.flush()
    cfg = load_config(ROOT / "config" / "demo.toml")
    for n in cfg:
        run_adapter(sess, n, cfg[n], offline=True, fixture_dir=FIX, today=TODAY)
    sess.flush()
    yield sess
    sess.close()


def fake_ai(sess, **over) -> AI:
    cfg = load_settings() | over
    return AI(sess, FakeBackend(json.loads((FIX / "ai_responses.json").read_text())), cfg)


# ----------------------------------------------------------------- code checks
def test_masking_hides_names_and_quotes_map_back():
    mk = Masker({"alp": ["Labor", "ALP"], "lnp": ["Liberal National Party", "LNP"], "lib": ["Liberal"]},
                {"Anthony Albanese": "alp"}, seed=1, party_names={"alp": "ALP", "lnp": "LNP", "lib": "LIB"})
    text = "The Liberal National Party says Labor under Anthony Albanese wasted money."
    masked = mk.mask(text)
    assert "Labor" not in masked and "Albanese" not in masked and "Liberal" not in masked
    alp = next(k for k, v in mk.labels.items() if v == "alp")
    q = f"{alp} under Politician 1 ({alp}) wasted money"
    assert quote_in(q, masked)
    assert mk.unmask(q, text) == "Labor under Anthony Albanese wasted money"
    assert mk.relabel(f"{alp} is criticised") == "ALP is criticised"


def test_made_up_quotes_are_rejected():
    assert not quote_in("spending caused all of the inflation", "Spending rose. Inflation rose.")
    assert not quote_in("too short", "too short")
    assert quote_in("Inflation  rose “sharply”", "Inflation rose \"sharply\" last year")


def test_article_text_skips_navigation():
    html = "<html><nav><p>Home News Sport Weather and more links here</p></nav><article><p>The minister said the " \
           "program had opened to applicants this week.</p></article></html>"
    assert article_text(html) == "The minister said the program had opened to applicants this week."


# ----------------------------------------------------------------- grading
def test_grade_takes_the_weaker_of_reader_and_checker():
    assert grade("evaluation_or_study", "causal_test", None)[0] == "A"
    assert grade("evaluation_or_study", "data_without_comparison", None)[0] == "B"
    assert grade("official_statistics", "causal_test", None)[0] == "B"
    assert grade("none", "causal_test", None)[0] == "D"
    assert grade("official_statistics", "claim_not_in_text", None)[0] is None


def test_wider_trend_downgrades_data_claims():
    ctx = {"verdict": "wider_trend", "note": "same elsewhere"}
    assert grade("official_statistics", "data_without_comparison", ctx) == ("C", "same elsewhere")
    assert grade("evaluation_or_study", "causal_test", ctx) == ("A", "same elsewhere")   # an evaluation still stands


def test_context_check_compares_with_peers(s):
    def series(sid, vals):
        ser = m.MetricSeries(id=sid, name=sid, unit="%", publisher="test", independence=m.Independence.STATISTICAL_AGENCY)
        for i, v in enumerate(vals):
            ser.points.append(m.MetricPoint(date=dt.date(2021 + i, 6, 30), value=v))
        s.add(ser)
    series("t_home", [1.5, 6.0, 5.5, 3.5])
    series("t_peer1", [1.0, 7.0, 6.0, 3.0])
    series("t_peer2", [2.0, 8.0, 4.5, 2.5])
    series("t_flat", [1.5, 1.6, 1.7, 1.6])
    s.flush()
    ind = {"x": {"id": "x", "name": "Inflation", "series": "t_home", "peers": ["t_peer1", "t_peer2"]},
           "y": {"id": "y", "name": "Inflation", "series": "t_home", "peers": ["t_flat"]}}
    wide = context_check(s, "x", dt.date(2022, 7, 1), months=12, ind=ind)
    assert wide["verdict"] == "wider_trend" and "2 of 2" in wide["note"]
    assert context_check(s, "y", dt.date(2022, 7, 1), months=12, ind=ind)["verdict"] == "differs"
    assert context_check(s, "missing", dt.date(2022, 7, 1), ind=ind) is None


# ----------------------------------------------------------------- full run with canned answers
def test_ai_run_reads_links_grades_and_publishes(s):
    ai = fake_ai(s)
    rep = airun.run(s, TODAY, fetcher=None, ai=ai)
    s.flush()
    assert rep.stopped is None and rep.read >= 6

    tafe = s.get(m.Promise, "fed-alp-free-tafe-construction")
    assert tafe.issues == ["skills-education", "housing"]          # shows under Housing too
    abc = s.scalar(select(m.Source).where(m.Source.url.contains("fixture-free-tafe-ncver")))
    link = s.scalar(select(m.EvidenceLink).where(m.EvidenceLink.source_id == abc.id))
    assert link.relation == "progress" and link.stance == "supports" and link.figures[0]["value"] == 24616

    # the reader said "study", the checker said "no real comparison": the weaker grade wins
    c = s.scalar(select(m.Claim).where(m.Claim.source_id == abc.id))
    assert c.grade == "B" and "different students" in c.checker_note

    # blame with no evidence is graded D and the framing is recorded with real names put back
    op = s.scalar(select(m.Source).where(m.Source.url.contains("fixture-spending-inflation")))
    blame = s.scalar(select(m.Claim).where(m.Claim.source_id == op.id))
    assert blame.grade == "D" and blame.party_id == "alp" and blame.direction == "blame"
    reading = s.scalar(select(m.SourceReading).where(m.SourceReading.source_id == op.id))
    types = {f["type"] for f in reading.framing}
    assert {"timing_as_cause", "ignores_wider_trend", "loaded_language"} <= types
    assert any("Labor took office" in f["quote"] for f in reading.framing)
    assert reading.tones == [{"party_id": "alp", "tone": "unfavourable", "basis": "Blames the party's spending for inflation."}]

    # cost-only framing of a rail project is flagged
    rail = s.scalar(select(m.Source).where(m.Source.url.contains("fixture-rail-cost")))
    rr = s.scalar(select(m.SourceReading).where(m.SourceReading.source_id == rail.id))
    assert rr.framing[0]["type"] == "cost_without_benefit"

    # the release said nothing about the apprentice payment: the AI unlinks it
    rel = s.scalar(select(m.Source).where(m.Source.url.contains("fixture-free-tafe-release")))
    gone = s.scalar(select(m.EvidenceLink).where(m.EvidenceLink.source_id == rel.id,
                                                 m.EvidenceLink.promise_id == "fed-alp-housing-apprentice-10k"))
    assert gone is None or (gone.relation == "not_about" and not gone.confirmed)

    # campaign: wire story + the party's own release merge into one published promise
    cand = s.scalar(select(m.CampaignCandidate))
    assert len(cand.sightings) == 2 and cand.promise_id
    p = s.get(m.Promise, cand.promise_id)
    assert p.origin == "campaign coverage" and p.party_id == "lnp" and p.made_at_url.startswith("https://lnp.org.au")
    assert p.issues == ["health", "regions"] and p.cost_aud == 120_000_000

    # comparisons: invented URL dropped, overstated verdict rejected by the checker, the sound one kept
    comps = [x for x in s.get(m.Promise, "vic-lib-2026-3").comparisons if x.origin == "automatic"]
    assert [x.country for x in comps] == ["Fixtureland (synthetic)"]


def test_second_run_is_free(s):
    ai = fake_ai(s)
    airun.run(s, TODAY, fetcher=None, ai=ai)
    assert ai.calls == 0 and ai.spent == 0


def test_single_source_campaign_promise_waits(s):
    src = s.scalar(select(m.Source).where(m.Source.url.contains("fixture-rural-nurses"), m.Source.kind == m.SourceKind.NEWS))
    c = m.CampaignCandidate(jurisdiction_code="QLD", election="x", party_id="alp", title="Something specific",
                            specific=True, sightings=[{"source_id": src.id, "outlet": "aap", "kind": "news",
                                                       "quote": "q", "date": "2026-12-01", "url": src.url}],
                            first_seen=TODAY)
    assert airun.ready_to_publish(c) == (False, "needs the party's own release or a second outlet")
    c.sightings = c.sightings + [dict(c.sightings[0], outlet="abc", source_id=-1)]
    assert airun.ready_to_publish(c)[0]
    c.specific = False
    assert not airun.ready_to_publish(c)[0]


def test_spending_limit_stops_calls(s):
    ai = fake_ai(s, max_usd_per_run=0.0)
    ai.spent = 0.0
    with pytest.raises(OverBudget):
        ai._check_budget()


def test_no_key_means_no_ai(s, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("PT_AI_FAKE", raising=False)
    assert not AI.from_env(s).available()


def test_coverage_is_relative_and_media_only(s):
    from ptracker.queries import coverage
    cov = coverage(s, min_articles=1)
    names = {g["key"] for g in cov["groups"]}
    assert "LNP (fixture)" not in names and "newscorp-au" in names
    nc = next(g for g in cov["groups"] if g["key"] == "newscorp-au")
    assert nc["claims"]["D"] == 1 and nc["framing"]["timing_as_cause"] == 1


def test_migration_adds_new_columns_to_existing_database(tmp_path):
    db = tmp_path / "old.db"
    shutil.copy(ROOT / "state" / "ptracker.db", db)
    eng = make_engine(f"sqlite:///{db}")
    init_db(eng)
    with Session(eng) as sess:
        p = sess.scalars(select(m.Promise)).first()
        assert isinstance(p.issues, (list, type(None)))   # column exists and loads


def test_fallback_tags_without_ai():
    eng = make_engine(f"sqlite:///{tempfile.mkdtemp()}/fb.db")
    init_db(eng)
    with Session(eng) as sess:
        seed(sess)
        sess.flush()
        airun.ensure_issues(sess)
        airun.fallback_tags(sess)
        assert set(sess.get(m.Promise, "fed-alp-free-tafe-construction").issues) == {"skills-education", "housing"}
        assert sess.get(m.Promise, "vic-lib-2026-2").issues == ["crime-justice"]


def test_fallback_tags_avoid_false_friends():
    eng = make_engine(f"sqlite:///{tempfile.mkdtemp()}/ff.db")
    init_db(eng)
    with Session(eng) as sess:
        seed(sess)
        sess.flush()
        airun.ensure_issues(sess)
        for pid, title, portfolio in [("x1", "Boost the first home owner grant to $30,000", "Housing"),
                                      ("x2", "Remove the public sector wage cap", "Industrial relations"),
                                      ("x3", "Fare-free Fridays on buses and light rail", "Transport")]:
            sess.add(m.Promise(id=pid, jurisdiction_code="ACT", party_id="alp", title=title, portfolio=portfolio,
                               made_on=dt.date(2024, 10, 19)))
        sess.flush()
        airun.fallback_tags(sess)
        assert sess.get(m.Promise, "x1").issues == ["housing"]
        assert "defence-foreign" not in sess.get(m.Promise, "x2").issues
        assert sess.get(m.Promise, "x3").issues == ["transport"]
