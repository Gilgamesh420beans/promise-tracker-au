"""Seed data: who governs where (as of 1 Dec 2026), parties, outlets, and the
worked-example promises from the spec. Anything not confirmed from a primary
source carries a verify_note so editors check it before launch.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy.orm import Session

from . import models as m
from .models import Independence as I
from .models import SourceKind as K
from .models import Status as S

D = dt.date.fromisoformat

PARTIES = [
    ("alp", "Australian Labor Party", "ALP", "#C62828", "1891 (federal caucus 1901)", ["Labor", "ALP", "Australian Labor Party"]),
    ("lib", "Liberal Party of Australia", "LIB", "#1C4F9C", "1944", ["Liberal Party", "Liberal"]),
    ("nat", "The Nationals", "NAT", "#2F6B3A", "1920 (as Country Party)", ["National Party", "Nationals"]),
    ("lnp", "Liberal National Party of Queensland", "LNP", "#1C4F9C", "2008", ["Liberal National Party", "LNP"]),
    ("clp", "Country Liberal Party", "CLP", "#E07A1F", "1974", ["Country Liberal"]),
    ("grn", "Australian Greens", "GRN", "#3F9A44", "1992", ["Greens"]),
    ("onp", "Pauline Hanson's One Nation", "ON", "#F2C230", "1997", ["One Nation"]),
    ("ind", "Independents and teals", "IND", "#3A9A9A", None, []),
]

# code, name, kind, gov party, leader, opposition party, opposition leader, term label, term start, verify
JURISDICTIONS = [
    ("FED", "Commonwealth of Australia", "federal", "alp", "Anthony Albanese", "lib", "Angus Taylor",
     "Albanese Labor Government (term 2)", "2025-05-13", None),
    ("NSW", "New South Wales", "state", "alp", "Chris Minns", "lib", "Kellie Sloane",
     "Minns Labor Government", "2023-03-28", None),
    ("VIC", "Victoria", "state", "lib", "Jess Wilson", "grn", "Ellen Sandell",
     "Wilson Liberal–National Government", "2026-11-30",
     "Sworn in 30 Nov 2026. The Greens became the official opposition after Labor's seat losses."),
    ("QLD", "Queensland", "state", "lnp", "David Crisafulli", "alp", "Steven Miles",
     "Crisafulli LNP Government", "2024-10-28", None),
    ("WA", "Western Australia", "state", "alp", "Roger Cook", "lib", "Basil Zempilas",
     "Cook Labor Government", "2025-03-08", "Term start taken as election date."),
    ("SA", "South Australia", "state", "alp", "Peter Malinauskas", "lib", "Ashton Hurn",
     "Malinauskas Labor Government (term 2)", "2026-03-21", "Confirm opposition leader after March 2026 election."),
    ("TAS", "Tasmania", "state", "lib", "Jeremy Rockliff", "alp", "Josh Willie",
     "Rockliff Liberal Government", "2025-07-19", "Confirm premier and term start."),
    ("ACT", "Australian Capital Territory", "territory", "alp", "Andrew Barr", "lib", "Mark Parton",
     "Barr Labor Government", "2024-10-19", "Term start taken as election date."),
    ("NT", "Northern Territory", "territory", "clp", "Lia Finocchiaro", "alp", "Selena Uibo",
     "Finocchiaro CLP Government", "2024-08-24", "Term start taken as election date."),
]

EARLIER_TERMS = [
    ("FED", "alp", "Anthony Albanese", "Albanese Labor Government (term 1)", "2022-05-23", "2025-05-13"),
    ("FED", "lib", "Scott Morrison", "Morrison Coalition Government", "2019-05-29", "2022-05-23"),
    ("VIC", "alp", "Ben Carroll", "Andrews–Allan–Carroll Labor Government (2022–26 term)", "2022-11-26", "2026-11-30"),
]

OUTLETS = [
    dict(id="newscorp-au", name="News Corp Australia",
         domains=["theaustralian.com.au", "heraldsun.com.au", "dailytelegraph.com.au", "couriermail.com.au",
                  "news.com.au", "adelaidenow.com.au", "themercury.com.au", "ntnews.com.au", "skynews.com.au"],
         owner_chain=[{"entity": "Murdoch family trust", "stake": "voting control", "note": "via Class B voting shares"},
                      {"entity": "News Corp (NASDAQ/ASX: NWS)", "stake": None},
                      {"entity": "News Corp Australia", "stake": "100%"}],
         commercial_interests=[{"topics": ["housing", "property", "planning", "negative gearing"],
                                "flag": "Property-market interest",
                                "description": "News Corp holds about 61% of REA Group (realestate.com.au).",
                                "from": None, "to": None,
                                "source_url": "https://www.sharecafe.com.au/2026/06/22/news-corp-navigates-complex-valuation/"}],
         funding_model="Commercial (advertising, subscriptions)",
         donor_aliases=["News Corp", "News Limited", "Nationwide News"]),
    dict(id="nine", name="Nine Entertainment",
         domains=["smh.com.au", "theage.com.au", "afr.com", "brisbanetimes.com.au", "watoday.com.au", "9news.com.au"],
         owner_chain=[{"entity": "Nine Entertainment Co. Holdings (ASX: NEC)", "stake": "listed, widely held"}],
         commercial_interests=[{"topics": ["housing", "property", "planning", "negative gearing"],
                                "flag": "Property-market interest (historical)",
                                "description": "Nine controlled about 60% of Domain until CoStar completed its takeover on 27 Aug 2025.",
                                "from": None, "to": "2025-08-27",
                                "source_url": "https://seekingalpha.com/pr/20213208-costar-group-completes-acquisition-of-domain-ushering-in-a-new-era-of-innovation-for"}],
         funding_model="Commercial (advertising, subscriptions)", donor_aliases=["Nine Entertainment", "Nine Network"]),
    dict(id="abc", name="ABC", domains=["abc.net.au"],
         owner_chain=[{"entity": "Commonwealth of Australia", "stake": "statutory corporation", "note": "ABC Act 1983"}],
         funding_model="Public (Commonwealth appropriation)"),
    dict(id="sbs", name="SBS", domains=["sbs.com.au"],
         owner_chain=[{"entity": "Commonwealth of Australia", "stake": "statutory corporation", "note": "SBS Act 1991"}],
         funding_model="Public appropriation + advertising"),
    dict(id="guardian-au", name="Guardian Australia", domains=["theguardian.com"],
         owner_chain=[{"entity": "Scott Trust Ltd", "stake": "100% of Guardian Media Group"}],
         funding_model="Reader contributions, advertising"),
    dict(id="aap", name="AAP", domains=["aap.com.au", "aapnews.aap.com.au"],
         owner_chain=[{"entity": "AAP (not-for-profit since 2020)", "stake": None, "note": "verify current ownership"}],
         funding_model="Newswire subscriptions, philanthropy"),
    dict(id="build-australia", name="Build Australia (trade press)", domains=["buildaustralia.com.au"],
         owner_chain=[{"entity": "[owner to verify]", "stake": None}], funding_model="Commercial (advertising)"),
]

SOURCES = [
    # key, kind, independence, url, title, publisher, outlet, date, flags for transparency
    ("dewr_32k", K.MINISTERIAL_RELEASE, I.MINISTER,
     "https://ministers.dewr.gov.au/giles/32000-new-apprentice-tradies-get-their-start-building-more-homes-backed-10k-incentives",
     "32,000 new apprentice tradies get their start building more homes, backed by $10k incentives",
     "Minister for Skills and Training", None, "2026-07-01", True,
     "32,563 apprentices in training under the housing stream in its first full year. Government's own figures."),
    ("dewr_11k", K.MINISTERIAL_RELEASE, I.MINISTER,
     "https://ministers.dewr.gov.au/giles/thousands-new-apprentices-government-backs-bigger-housing-workforce",
     "Thousands of new apprentices as Government backs a bigger housing workforce",
     "Minister for Skills and Training", None, "2026-01-15", True,
     "11,407 commencements in the first six months (VIC 3,374, NSW 2,773). Government's own figures."),
    ("dewr_completions", K.MINISTERIAL_RELEASE, I.MINISTER,
     "https://ministers.dewr.gov.au/rishworth/trade-apprentice-completions-reach-highest-level-decade",
     "Trade apprentice completions reach highest level in a decade",
     "Minister for Employment", None, "2026-06-25", True,
     "Reports NCVER March-quarter 2026 data: trade completions +10%, commencements +2%; incentives locked in to 30 June 2029."),
    ("nsw_free_tafe", K.MINISTERIAL_RELEASE, I.MINISTER,
     "https://education.nsw.gov.au/skills-nsw/skills-news/free-tafe-construction-course-oversubscribed.html",
     "Free TAFE construction course oversubscribed", "NSW Department of Education", None, "2026-08-03", True,
     "24,616 Free TAFE Construction enrolments 1 Jan 2025 – 31 Mar 2026 against a 20,000 target for end-2026."),
    ("master_builders", K.INDUSTRY, I.INDEPENDENT, "https://masterbuilders.com.au/?p=13745",
     "Latest apprenticeship data reveals more to do on housing workforce gap", "Master Builders Australia",
     None, "2026-03-30", True,
     "Says NCVER data showed the weakest industry result in over four years, driven by fewer new starters."),
    ("build_aus", K.NEWS, I.INDEPENDENT,
     "https://www.buildaustralia.com.au/trending/free-tafe-is-filling-construction-courses-but-will-it-fill-worksites/",
     "Free TAFE is filling construction courses, but will it fill worksites?", "Build Australia",
     "build-australia", "2026-11-13", True,
     "Enrolments beat target; argues completions are the real test."),
    ("esdc_eval", K.INTL_EVALUATION, I.INDEPENDENT,
     "https://www.canada.ca/en/employment-social-development/corporate/reports/evaluations/apprenticeship-grants.html",
     "Evaluation of the Apprenticeship Grants", "Employment and Social Development Canada", None, "2019-06-01", False,
     "Grants made a limited contribution to attracting people into trades; seen as a bonus rather than an incentive."),
    ("resfound", K.ANALYSIS, I.INDEPENDENT,
     "https://www.resolutionfoundation.org/publications/trading-up-or-trading-off/",
     "Trading up or trading off?", "Resolution Foundation", None, "2019-01-01", False,
     "Starts fell 25% 2014/15–2017/18, mainly at lower levels; little evidence the levy caused that fall."),
    ("aut_nz", K.ANALYSIS, I.INDEPENDENT, "https://www.aut.ac.nz/news/stories/did-fees-free-help-widen-access-to-uni",
     "Did fees-free help widen access to uni?", "Auckland University of Technology (NZPRI)", None, "2026-05-01", False,
     "Little evidence a fees-free first year widened tertiary access."),
]

PROMISES = [
    dict(id="fed-alp-housing-apprentice-10k", jurisdiction_code="FED", party_id="alp", leader="Anthony Albanese",
         title="$10,000 for new housing construction apprentices",
         quote="$10,000 incentive payment for Australians in construction apprenticeships",
         made_at_url="https://www.pm.gov.au/media/albanese-labor-government-building-victorias-future-fee-free-tafe",
         made_on=D("2025-05-03"), topics=["skills", "housing"], portfolio="Skills & housing",
         target_metric="Housing construction apprentice commencements", deadline=D("2025-07-01"),
         keywords=["Key Apprenticeship Program", "$10,000", "housing construction apprentice",
                   "housing construction apprentices"],
         metric_series_ids=["kap_housing_apprentices"],
         verify_note="made_on set to 2025 election day; replace with the announcement date and add the program guidelines as a primary source.",
         status=(S.DELIVERED, m.Outcome.CONTESTED, "2025-07-01", "Program opened 1 July 2025.", ["dewr_completions", "dewr_32k"]),
         milestones=[("promised", "2025-05-03", "Election commitment"), ("commenced", "2025-07-01", "Housing stream opens")],
         evidence=[("dewr_32k", "supports"), ("dewr_11k", "supports"), ("dewr_completions", "supports"),
                   ("master_builders", "contradicts"), ("build_aus", "context")]),
    dict(id="fed-alp-free-tafe-construction", jurisdiction_code="FED", party_id="alp", leader="Anthony Albanese",
         title="Free TAFE Construction: 20,000 enrolments by end-2026",
         quote=None, made_on=D("2024-12-01"), topics=["skills", "housing"], portfolio="Skills & housing",
         target_metric="Free TAFE Construction enrolments", target_value=20000, deadline=D("2026-12-31"),
         keywords=["Free TAFE Construction", "Free Construction", "construction enrolments"],
         metric_series_ids=["free_tafe_construction"],
         verify_note="made_on approximate (program counted from 1 Jan 2025); confirm announcement date.",
         status=(S.DELIVERED, m.Outcome.TOO_EARLY, "2026-08-03", "Target met early: 24,616 enrolments by 31 Mar 2026.", ["nsw_free_tafe"]),
         milestones=[("commenced", "2025-01-01", "Enrolments open")],
         evidence=[("nsw_free_tafe", "supports"), ("build_aus", "context")]),
]

VIC_NEW = [("Tougher penalties for serious offences", ["sentencing", "serious offences"]),
           ("Bail law reforms", ["bail"]),
           ("More housing development", ["housing supply", "planning reform"]),
           ("Restore weekly rubbish collection", ["weekly rubbish", "bin collection"]),
           ("Freeze non-frontline public sector positions", ["hiring freeze", "public sector jobs"])]

SERIES = [
    ("kap_housing_apprentices", "Housing construction apprentices under the Key Apprenticeship Program (cumulative)",
     "apprentices", "DEWR (government-reported)", I.MINISTER, [("2026-01-01", 11407, "first 6 months"),
                                                              ("2026-04-30", 25000, "Jul 2025 – Apr 2026"),
                                                              ("2026-07-01", 32563, "first full year")]),
    ("free_tafe_construction", "Free TAFE Construction enrolments (cumulative)", "enrolments",
     "DEWR / NSW Education (government-reported)", I.MINISTER, [("2026-03-31", 24616, "1 Jan 2025 – 31 Mar 2026")]),
]

COMPARISONS = [
    ("fed-alp-housing-apprentice-10k", "Canada", "Apprenticeship Incentive and Completion Grants", "2007/2009 – Mar 2025",
     False, "High", "Cash paid to apprentices in stages; similar target group.",
     "Government evaluation found a limited contribution to attracting people into trades; many saw the grants as a bonus, not an incentive.",
     "Mixed", "Smaller payments (up to C$4,000 combined); all Red Seal trades, not housing only.", "esdc_eval"),
    ("fed-alp-housing-apprentice-10k", "England", "Apprenticeship Levy", "2017 –", True, "Low",
     "Payroll levy on large employers rather than a payment to apprentices.",
     "Starts were 25% lower in 2017/18 than 2014/15, mainly at lower levels; one analysis found little evidence the levy caused the fall, while higher-level starts more than doubled.",
     "Mixed", "Funds employers' training, not apprentices directly.", "resfound"),
    ("fed-alp-free-tafe-construction", "New Zealand", "Fees-Free first year of tertiary study", "2018 – 2024", False, "Medium",
     "Removes tuition fees for new students.",
     "A 2026 study found little evidence it widened access; replaced by a final-year model from 2025.",
     "Didn't work", "NZ students already had interest-free tuition loans, so fees were a smaller barrier.", "aut_nz"),
]


def seed(s: Session) -> None:
    if s.get(m.Jurisdiction, "FED"):
        return  # already seeded
    for pid, name, short, colour, founded, aliases in PARTIES:
        s.add(m.Party(id=pid, name=name, short=short, colour=colour, founded=founded, aliases=aliases))
    people: dict[str, m.Person] = {}

    def person(name: str | None, party: str | None):
        if not name:
            return None
        if name not in people:
            people[name] = m.Person(name=name, party_id=party)
            s.add(people[name])
        return people[name]

    s.flush()
    terms: dict[str, m.GovernmentTerm] = {}
    for code, jname, kind, gp, leader, op, ol, label, start, verify in JURISDICTIONS:
        j = m.Jurisdiction(code=code, name=jname, kind=kind, opposition_party_id=op, verify_note=verify)
        s.add(j)
        s.flush()
        lp, olp = person(leader, gp), person(ol, op)
        s.flush()
        j.opposition_leader_id = olp.id if olp else None
        t = m.GovernmentTerm(jurisdiction_code=code, party_id=gp, leader_id=lp.id, label=label, sworn_in=D(start))
        s.add(t)
        terms[code] = t
    for code, party, leader, label, start, end in EARLIER_TERMS:
        lp = person(leader, party)
        s.flush()
        s.add(m.GovernmentTerm(jurisdiction_code=code, party_id=party, leader_id=lp.id, label=label,
                               sworn_in=D(start), ended=D(end)))
    j_sa = s.get(m.Jurisdiction, "SA")
    j_sa.crossbench_note = "One Nation ~21% primary vote (Mar 2026)"
    for o in OUTLETS:
        s.add(m.Outlet(**o))
    s.flush()

    src: dict[str, m.Source] = {}
    for key, kind, ind, url, title, publisher, outlet, date, data_links, summary in SOURCES:
        author = None
        if key == "build_aus":
            author = m.Author(name="Peter Chambers", outlet_id="build-australia", beat="construction")
            s.add(author)
            s.flush()
        src[key] = m.Source(kind=kind, independence=ind, url=url, title=title, publisher=publisher, outlet_id=outlet,
                            author_id=author.id if author else None, has_named_author=author is not None,
                            published_at=D(date), links_to_data=data_links, summary=summary,
                            label="news report" if kind == K.NEWS else None, adapter="seed")
        s.add(src[key])
    for sid, name, unit, publisher, ind, pts in SERIES:
        ser = m.MetricSeries(id=sid, name=name, unit=unit, publisher=publisher, independence=ind)
        ser.points = [m.MetricPoint(date=D(d), value=v, label=l) for d, v, l in pts]
        s.add(ser)
    s.flush()

    for p in PROMISES:
        p = dict(p)
        status, outcome, eff, reason, ev_keys = p.pop("status")
        milestones, evidence, leader = p.pop("milestones"), p.pop("evidence"), p.pop("leader")
        pr = m.Promise(**p, term_id=terms[p["jurisdiction_code"]].id, person_id=people[leader].id)
        s.add(pr)
        s.flush()
        for t, d, label in milestones:
            pr.milestones.append(m.Milestone(type=t, date=D(d), label=label))
        for key, stance in evidence:
            from .matching import layer_for
            pr.evidence.append(m.EvidenceLink(source_id=src[key].id, layer=layer_for(src[key].kind), stance=stance,
                                              confirmed=True, confirmed_by="seed"))
        pr.statuses.append(m.StatusChange(status=S.NOT_STARTED, effective_from=pr.made_on,
                                          reason="Promise recorded.", approved_by="seed"))
        pr.statuses.append(m.StatusChange(status=status, outcome=outcome, effective_from=D(eff), reason=reason,
                                          evidence_source_ids=[src[k].id for k in ev_keys],
                                          approved_by="seed (editor to verify)"))
    for i, (title, kws) in enumerate(VIC_NEW, 1):
        pr = m.Promise(id=f"vic-lib-2026-{i}", jurisdiction_code="VIC", party_id="lib", term_id=terms["VIC"].id,
                       person_id=people["Jess Wilson"].id, title=title, made_on=D("2026-06-01"), keywords=kws,
                       topics=["crime"] if i <= 2 else ["housing"] if i == 3 else ["local services"] if i == 4 else ["public sector"],
                       portfolio="Justice" if i <= 2 else "Planning" if i == 3 else "Local government" if i == 4 else "Treasury",
                       verify_note="Campaign policy announced from June 2026; add exact wording, date and costing.")
        pr.statuses.append(m.StatusChange(status=S.NOT_STARTED, effective_from=D("2026-11-28"),
                                          reason="New government; no bill or funding yet.", approved_by="seed"))
        s.add(pr)
    s.flush()
    for (pid, country, name, years, running, sim, simn, what, verdict, diff, key) in COMPARISONS:
        s.add(m.IntlComparison(promise_id=pid, country=country, policy_name=name, years=years, still_running=running,
                               similarity=sim, similarity_notes=simn, what_happened=what, verdict=verdict,
                               key_difference=diff, source_id=src[key].id))
