"""Data model, following the spec's 'Architecture and data model' section."""
from __future__ import annotations

import datetime as dt
import enum

from sqlalchemy import (JSON, Boolean, Date, DateTime, Enum, Float, ForeignKey,
                        Integer, String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Status(str, enum.Enum):
    NOT_STARTED = "Not started"
    IN_PROGRESS = "In progress"
    DELIVERED = "Delivered"
    PARTLY_DELIVERED = "Partly delivered"
    STALLED = "Stalled"
    BROKEN = "Broken"
    CANCELLED = "Cancelled"
    QUIETLY_DROPPED = "Quietly dropped"
    ENDED_WITH_GOVERNMENT = "Ended with government"


class Outcome(str, enum.Enum):
    IMPROVING = "Improving"
    NO_CLEAR_CHANGE = "No clear change"
    WORSENING = "Worsening"
    TOO_EARLY = "Too early"
    CONTESTED = "Too early / contested"


class SourceKind(str, enum.Enum):
    LEGISLATION = "legislation"            # Act, bill, regulation, gazette
    OFFICIAL_DATA = "official_data"        # ABS, NCVER, AIHW, department dashboards
    AUDIT = "audit"                        # ANAO, state auditors, PBO
    PEER_REVIEWED = "peer_reviewed"
    INTL_EVALUATION = "intl_evaluation"    # foreign govt evaluations
    NEWS = "news"
    ANALYSIS = "analysis"                  # think tanks, university briefs
    INDUSTRY = "industry"
    OPINION = "opinion"
    MINISTERIAL_RELEASE = "ministerial_release"
    PARTY = "party"
    SOCIAL = "social"


class Independence(str, enum.Enum):
    INDEPENDENT = "independent"
    STATISTICAL_AGENCY = "statistical_agency"
    MINISTER = "minister"                  # the promiser's own government
    PARTY = "party"


class Jurisdiction(Base):
    __tablename__ = "jurisdiction"
    code: Mapped[str] = mapped_column(String(8), primary_key=True)   # FED, NSW, VIC ...
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(16))                     # federal | state | territory
    lower_house_seats: Mapped[int | None] = mapped_column(Integer)
    upper_house_seats: Mapped[int | None] = mapped_column(Integer)
    next_election: Mapped[str | None] = mapped_column(String(40))
    opposition_party_id: Mapped[str | None] = mapped_column(ForeignKey("party.id"))
    opposition_leader_id: Mapped[int | None] = mapped_column(ForeignKey("person.id"))
    crossbench_note: Mapped[str | None] = mapped_column(String(120))
    verify_note: Mapped[str | None] = mapped_column(String(200))


class Party(Base):
    __tablename__ = "party"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    short: Mapped[str] = mapped_column(String(16))
    colour: Mapped[str] = mapped_column(String(9))
    founded: Mapped[str | None] = mapped_column(String(40))
    history_md: Mapped[str | None] = mapped_column(Text)
    aliases: Mapped[list] = mapped_column(JSON, default=list)   # for matching donation recipients


class Person(Base):
    __tablename__ = "person"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    party_id: Mapped[str | None] = mapped_column(ForeignKey("party.id"))
    roles: Mapped[list] = mapped_column(JSON, default=list)          # [{office, start, end}]
    achievements: Mapped[list] = mapped_column(JSON, default=list)   # [{text, source_url}]


class GovernmentTerm(Base):
    __tablename__ = "government_term"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    jurisdiction_code: Mapped[str] = mapped_column(ForeignKey("jurisdiction.code"))
    party_id: Mapped[str] = mapped_column(ForeignKey("party.id"))
    leader_id: Mapped[int | None] = mapped_column(ForeignKey("person.id"))
    label: Mapped[str] = mapped_column(String(120))
    sworn_in: Mapped[dt.date] = mapped_column(Date)
    ended: Mapped[dt.date | None] = mapped_column(Date)
    seats_lower: Mapped[int | None] = mapped_column(Integer)
    seats_upper: Mapped[int | None] = mapped_column(Integer)

    party: Mapped[Party] = relationship()
    leader: Mapped[Person | None] = relationship()


class Promise(Base):
    __tablename__ = "promise"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)   # stable URL slug
    jurisdiction_code: Mapped[str] = mapped_column(ForeignKey("jurisdiction.code"))
    party_id: Mapped[str] = mapped_column(ForeignKey("party.id"))
    person_id: Mapped[int | None] = mapped_column(ForeignKey("person.id"))
    term_id: Mapped[int | None] = mapped_column(ForeignKey("government_term.id"))
    made_in_government: Mapped[bool] = mapped_column(Boolean, default=True)
    title: Mapped[str] = mapped_column(String(300))
    quote: Mapped[str | None] = mapped_column(String(200))           # keep under 15 words
    made_on: Mapped[dt.date] = mapped_column(Date)
    made_at_url: Mapped[str | None] = mapped_column(String(500))
    topics: Mapped[list] = mapped_column(JSON, default=list)
    portfolio: Mapped[str | None] = mapped_column(String(80))
    target_metric: Mapped[str | None] = mapped_column(String(200))
    target_value: Mapped[float | None] = mapped_column(Float)
    deadline: Mapped[dt.date | None] = mapped_column(Date)
    cost_aud: Mapped[float | None] = mapped_column(Float)
    is_aspiration: Mapped[bool] = mapped_column(Boolean, default=False)
    keywords: Mapped[list] = mapped_column(JSON, default=list)        # phrases for matching
    issues: Mapped[list] = mapped_column(JSON, default=list)          # issue ids, e.g. ["housing", "skills"]
    origin: Mapped[str | None] = mapped_column(String(40))            # seed | official list | campaign coverage
    metric_series_ids: Mapped[list] = mapped_column(JSON, default=list)
    verify_note: Mapped[str | None] = mapped_column(String(300))   # what an editor still has to check

    statuses: Mapped[list["StatusChange"]] = relationship(order_by="StatusChange.effective_from",
                                                          cascade="all, delete-orphan")
    evidence: Mapped[list["EvidenceLink"]] = relationship(cascade="all, delete-orphan")
    milestones: Mapped[list["Milestone"]] = relationship(order_by="Milestone.date",
                                                         cascade="all, delete-orphan")
    comparisons: Mapped[list["IntlComparison"]] = relationship(cascade="all, delete-orphan")
    term: Mapped["GovernmentTerm | None"] = relationship()
    source_ref: Mapped[str | None] = mapped_column(String(160))   # e.g. pbo-ecr-2025:ALP-123 for imported promises

    @property
    def current(self) -> "StatusChange | None":
        return self.statuses[-1] if self.statuses else None

    @property
    def status(self) -> Status:
        return self.current.status if self.current else Status.NOT_STARTED


class StatusChange(Base):
    __tablename__ = "status_change"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    promise_id: Mapped[str] = mapped_column(ForeignKey("promise.id"))
    status: Mapped[Status] = mapped_column(Enum(Status))
    outcome: Mapped[Outcome | None] = mapped_column(Enum(Outcome))
    effective_from: Mapped[dt.date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    evidence_source_ids: Mapped[list] = mapped_column(JSON, default=list)
    approved_by: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Instrument(Base):
    """A bill, Act, budget measure or program a promise depends on."""
    __tablename__ = "instrument"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    jurisdiction_code: Mapped[str] = mapped_column(ForeignKey("jurisdiction.code"))
    type: Mapped[str] = mapped_column(String(20))         # bill | act | program | budget_measure
    external_id: Mapped[str] = mapped_column(String(80))  # e.g. C2025A00012, r7300
    title: Mapped[str] = mapped_column(String(400))
    url: Mapped[str | None] = mapped_column(String(500))
    stage: Mapped[str | None] = mapped_column(String(80))
    introduced_on: Mapped[dt.date | None] = mapped_column(Date)
    passed_on: Mapped[dt.date | None] = mapped_column(Date)
    commenced_on: Mapped[dt.date | None] = mapped_column(Date)
    starts_on: Mapped[dt.date | None] = mapped_column(Date)       # when a passed law (or an announced change) takes effect
    summary: Mapped[str | None] = mapped_column(Text)            # one plain-English line: what it would change
    checked_on: Mapped[dt.date | None] = mapped_column(Date)      # when the stage was last confirmed
    promise_ref: Mapped[str | None] = mapped_column(String(120))  # source_ref of a related promise, if any
    relation: Mapped[str | None] = mapped_column(String(20))      # decisions only: keeps | partly | breaks | not-promised
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow,
                                                    onupdate=utcnow)
    __table_args__ = (UniqueConstraint("jurisdiction_code", "type", "external_id"),)


class Milestone(Base):
    __tablename__ = "milestone"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    promise_id: Mapped[str] = mapped_column(ForeignKey("promise.id"))
    type: Mapped[str] = mapped_column(String(30))   # promised|funded|introduced|passed|commenced|status
    date: Mapped[dt.date] = mapped_column(Date)
    label: Mapped[str | None] = mapped_column(String(200))
    instrument_id: Mapped[int | None] = mapped_column(ForeignKey("instrument.id"))
    source_id: Mapped[int | None] = mapped_column(ForeignKey("source.id"))


class MetricSeries(Base):
    __tablename__ = "metric_series"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    unit: Mapped[str] = mapped_column(String(40))
    publisher: Mapped[str] = mapped_column(String(120))
    independence: Mapped[Independence] = mapped_column(Enum(Independence))
    source_url: Mapped[str | None] = mapped_column(String(500))
    baseline_period: Mapped[str | None] = mapped_column(String(60))
    points: Mapped[list["MetricPoint"]] = relationship(order_by="MetricPoint.date",
                                                       cascade="all, delete-orphan")


class MetricPoint(Base):
    __tablename__ = "metric_point"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    series_id: Mapped[str] = mapped_column(ForeignKey("metric_series.id"))
    date: Mapped[dt.date] = mapped_column(Date)
    value: Mapped[float] = mapped_column(Float)
    label: Mapped[str | None] = mapped_column(String(120))
    __table_args__ = (UniqueConstraint("series_id", "date", "label"),)


class Outlet(Base):
    __tablename__ = "outlet"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    domains: Mapped[list] = mapped_column(JSON, default=list)
    owner_chain: Mapped[list] = mapped_column(JSON, default=list)          # [{entity, stake, note}]
    commercial_interests: Mapped[list] = mapped_column(JSON, default=list)  # [{topics, description, from, to, source_url}]
    funding_model: Mapped[str | None] = mapped_column(String(120))
    donor_aliases: Mapped[list] = mapped_column(JSON, default=list)        # names used in AEC data
    corrections_3y: Mapped[int] = mapped_column(Integer, default=0)
    findings_upheld_3y: Mapped[int] = mapped_column(Integer, default=0)
    factcheck_negative_3y: Mapped[int] = mapped_column(Integer, default=0)
    # Until an editor has checked corrections/Press Council/ACMA records, zero counts mean 'unknown', not 'clean'
    track_record_reviewed: Mapped[bool] = mapped_column(Boolean, default=False)


class Author(Base):
    __tablename__ = "author"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    outlet_id: Mapped[str | None] = mapped_column(ForeignKey("outlet.id"))
    beat: Mapped[str | None] = mapped_column(String(80))
    corrections_3y: Mapped[int] = mapped_column(Integer, default=0)
    findings_upheld_3y: Mapped[int] = mapped_column(Integer, default=0)
    factcheck_negative_3y: Mapped[int] = mapped_column(Integer, default=0)
    declared_affiliations: Mapped[list] = mapped_column(JSON, default=list)
    __table_args__ = (UniqueConstraint("name", "outlet_id"),)


class Source(Base):
    __tablename__ = "source"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[SourceKind] = mapped_column(Enum(SourceKind))
    independence: Mapped[Independence] = mapped_column(Enum(Independence))
    url: Mapped[str] = mapped_column(String(600), unique=True)
    title: Mapped[str] = mapped_column(String(500))
    publisher: Mapped[str | None] = mapped_column(String(160))
    outlet_id: Mapped[str | None] = mapped_column(ForeignKey("outlet.id"))
    author_id: Mapped[int | None] = mapped_column(ForeignKey("author.id"))
    published_at: Mapped[dt.date | None] = mapped_column(Date)
    label: Mapped[str | None] = mapped_column(String(20))       # news report | analysis | opinion
    summary: Mapped[str | None] = mapped_column(Text)           # editor-written, public
    feed_excerpt: Mapped[str | None] = mapped_column(Text)      # from feed; internal only
    content_hash: Mapped[str | None] = mapped_column(String(64))
    fetched_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    raw_path: Mapped[str | None] = mapped_column(String(400))
    adapter: Mapped[str | None] = mapped_column(String(40))
    jurisdiction: Mapped[str | None] = mapped_column(String(8))   # from the feed config, if it covers one place
    has_named_author: Mapped[bool] = mapped_column(Boolean, default=False)
    has_date: Mapped[bool] = mapped_column(Boolean, default=True)
    links_to_data: Mapped[bool] = mapped_column(Boolean, default=False)
    method_explained: Mapped[bool] = mapped_column(Boolean, default=False)
    signals: Mapped[list] = mapped_column(JSON, default=list)   # e.g. ["cancellation"]
    reliability: Mapped[float | None] = mapped_column(Float)
    reliability_breakdown: Mapped[dict | None] = mapped_column(JSON)
    flags: Mapped[list] = mapped_column(JSON, default=list)     # transparency flags shown to readers
    score_override: Mapped[float | None] = mapped_column(Float)
    override_reason: Mapped[str | None] = mapped_column(Text)

    outlet: Mapped[Outlet | None] = relationship()
    author: Mapped[Author | None] = relationship()


class EvidenceLink(Base):
    __tablename__ = "evidence_link"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    promise_id: Mapped[str] = mapped_column(ForeignKey("promise.id"))
    source_id: Mapped[int] = mapped_column(ForeignKey("source.id"))
    layer: Mapped[int] = mapped_column(Integer)            # 1 legislation, 2 official data, 3 news/other
    stance: Mapped[str] = mapped_column(String(20), default="context")  # supports|contradicts|context|cancellation
    match_score: Mapped[float] = mapped_column(Float, default=1.0)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmed_by: Mapped[str | None] = mapped_column(String(80))
    # Score of this source *for this promise* (conflict flags depend on the promise's topics/party)
    reliability: Mapped[float | None] = mapped_column(Float)
    reliability_breakdown: Mapped[dict | None] = mapped_column(JSON)
    flags: Mapped[list] = mapped_column(JSON, default=list)
    # Filled when the AI reader has read the source: what it says about this promise
    relation: Mapped[str | None] = mapped_column(String(24))   # progress|setback|cancellation|government_claim|...
    ai_summary: Mapped[str | None] = mapped_column(String(300))
    ai_quote: Mapped[str | None] = mapped_column(String(400))
    figures: Mapped[list] = mapped_column(JSON, default=list)
    source: Mapped[Source] = relationship()
    __table_args__ = (UniqueConstraint("promise_id", "source_id"),)


class Donation(Base):
    """One itemised receipt disclosed by a party (donation, other receipt, public funding...)."""
    __tablename__ = "donation"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    donor_name: Mapped[str] = mapped_column(String(200))
    donor_outlet_id: Mapped[str | None] = mapped_column(ForeignKey("outlet.id"))
    recipient_name: Mapped[str] = mapped_column(String(200))
    recipient_party_id: Mapped[str | None] = mapped_column(ForeignKey("party.id"))
    amount_aud: Mapped[float] = mapped_column(Float)
    financial_year: Mapped[str] = mapped_column(String(9))     # 2024-25 (or calendar year "2027" under the new federal scheme)
    disclosure_threshold_note: Mapped[str | None] = mapped_column(String(120))
    register_url: Mapped[str | None] = mapped_column(String(500))
    jurisdiction: Mapped[str] = mapped_column(String(8), default="FED")        # which register it came from
    branch_state: Mapped[str | None] = mapped_column(String(8))                # state branch of the recipient, if any
    receipt_type: Mapped[str] = mapped_column(String(40), default="Donation")  # Donation | Other receipt | Public funding | Subscription
    donor_kind: Mapped[str] = mapped_column(String(14), default="organisation")  # organisation | individual
    sector: Mapped[str] = mapped_column(String(40), default="Unclassified")
    seq: Mapped[int] = mapped_column(Integer, default=1)   # 2nd identical receipt in the same return = seq 2
    __table_args__ = (UniqueConstraint("jurisdiction", "donor_name", "recipient_name", "financial_year", "amount_aud",
                                       "receipt_type", "seq"),)


class PartyReturn(Base):
    """Total receipts a party branch reported for a year. Total minus itemised = undisclosed."""
    __tablename__ = "party_return"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    jurisdiction: Mapped[str] = mapped_column(String(8))
    recipient_name: Mapped[str] = mapped_column(String(200))
    party_id: Mapped[str | None] = mapped_column(ForeignKey("party.id"))
    branch_state: Mapped[str | None] = mapped_column(String(8))
    financial_year: Mapped[str] = mapped_column(String(9))
    total_receipts: Mapped[float] = mapped_column(Float)
    register_url: Mapped[str | None] = mapped_column(String(500))
    __table_args__ = (UniqueConstraint("jurisdiction", "recipient_name", "financial_year"),)


class IntlComparison(Base):
    __tablename__ = "intl_comparison"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    promise_id: Mapped[str] = mapped_column(ForeignKey("promise.id"))
    country: Mapped[str] = mapped_column(String(60))
    policy_name: Mapped[str] = mapped_column(String(200))
    years: Mapped[str] = mapped_column(String(40))
    still_running: Mapped[bool] = mapped_column(Boolean, default=False)
    similarity: Mapped[str] = mapped_column(String(10))   # High | Medium | Low
    similarity_notes: Mapped[str] = mapped_column(Text)
    what_happened: Mapped[str] = mapped_column(Text)
    verdict: Mapped[str] = mapped_column(String(30))      # Worked | Mixed | Didn't work | Unclear
    key_difference: Mapped[str] = mapped_column(Text)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("source.id"))
    scope: Mapped[str] = mapped_column(String(14), default="international")   # international | state
    origin: Mapped[str] = mapped_column(String(14), default="hand")           # hand | automatic
    cited_text: Mapped[str | None] = mapped_column(Text)        # the passage of the evaluation relied on
    checker_note: Mapped[str | None] = mapped_column(Text)
    source: Mapped[Source | None] = relationship()


class StatusProposal(Base):
    """Machine-proposed status change, waiting for an editor."""
    __tablename__ = "status_proposal"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    promise_id: Mapped[str] = mapped_column(ForeignKey("promise.id"))
    current_status: Mapped[Status] = mapped_column(Enum(Status))
    proposed_status: Mapped[Status] = mapped_column(Enum(Status))
    reason: Mapped[str] = mapped_column(Text)
    evidence_source_ids: Mapped[list] = mapped_column(JSON, default=list)
    state: Mapped[str] = mapped_column(String(12), default="pending")   # pending|approved|rejected
    reviewer: Mapped[str | None] = mapped_column(String(80))
    review_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reviewed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))


class RawFetch(Base):
    """Audit trail: what a page said when we fetched it."""
    __tablename__ = "raw_fetch"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    adapter: Mapped[str] = mapped_column(String(40))
    url: Mapped[str] = mapped_column(String(600))
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status_code: Mapped[int | None] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    path: Mapped[str] = mapped_column(String(400))


class CorrectionRequest(Base):
    __tablename__ = "correction_request"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    target: Mapped[str] = mapped_column(String(200))    # e.g. promise/<id>
    text: Mapped[str] = mapped_column(Text)
    contact: Mapped[str | None] = mapped_column(String(200))
    state: Mapped[str] = mapped_column(String(12), default="new")
    response: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Issue(Base):
    """A heading promises are grouped under (housing, cost of living...)."""
    __tablename__ = "issue"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(String(300))
    origin: Mapped[str] = mapped_column(String(14), default="config")   # config | automatic
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SourceReading(Base):
    """What the AI reader found in one source. One row per source; never re-read."""
    __tablename__ = "source_reading"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("source.id"), unique=True)
    read_from: Mapped[str] = mapped_column(String(10))           # full | summary
    tones: Mapped[list] = mapped_column(JSON, default=list)      # [{party_id, tone, basis}]
    framing: Mapped[list] = mapped_column(JSON, default=list)    # [{type, quote, note}] (quotes verified)
    issues: Mapped[list] = mapped_column(JSON, default=list)
    new_issue: Mapped[str | None] = mapped_column(String(80))
    rejected: Mapped[int] = mapped_column(Integer, default=0)    # items dropped because the quote wasn't in the text
    model: Mapped[str] = mapped_column(String(60))
    prompt_version: Mapped[str] = mapped_column(String(12))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    source: Mapped[Source] = relationship()


class Claim(Base):
    """A cause-and-effect or outcome claim made in a source, graded on the evidence behind it."""
    __tablename__ = "claim"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("source.id"))
    promise_id: Mapped[str | None] = mapped_column(ForeignKey("promise.id"))
    party_id: Mapped[str | None] = mapped_column(ForeignKey("party.id"))
    text: Mapped[str] = mapped_column(String(400))       # the claim in neutral words
    quote: Mapped[str] = mapped_column(String(400))      # verified to appear in the source
    claim_type: Mapped[str] = mapped_column(String(12))  # causal | outcome
    direction: Mapped[str] = mapped_column(String(10))   # credit | blame | neutral
    evidence_cited: Mapped[str] = mapped_column(String(30))
    evidence_ref: Mapped[str | None] = mapped_column(String(300))
    indicator: Mapped[str | None] = mapped_column(String(40))
    checker_evidence: Mapped[str | None] = mapped_column(String(30))
    checker_note: Mapped[str | None] = mapped_column(String(400))
    context_note: Mapped[str | None] = mapped_column(String(400))
    grade: Mapped[str] = mapped_column(String(1))        # A evaluation | B official data | C timing/opinion | D none
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    source: Mapped[Source] = relationship()


class CampaignCandidate(Base):
    """A promise spotted in campaign coverage, waiting for enough evidence to be published."""
    __tablename__ = "campaign_candidate"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    jurisdiction_code: Mapped[str] = mapped_column(String(8))
    election: Mapped[str] = mapped_column(String(40))
    party_id: Mapped[str] = mapped_column(ForeignKey("party.id"))
    title: Mapped[str] = mapped_column(String(300))
    specific: Mapped[bool] = mapped_column(Boolean, default=True)
    cost_aud: Mapped[float | None] = mapped_column(Float)
    deadline: Mapped[str | None] = mapped_column(String(40))
    target: Mapped[str | None] = mapped_column(String(200))
    portfolio: Mapped[str | None] = mapped_column(String(80))
    issues: Mapped[list] = mapped_column(JSON, default=list)
    sightings: Mapped[list] = mapped_column(JSON, default=list)   # [{source_id, outlet_id, kind, quote, date}]
    promise_id: Mapped[str | None] = mapped_column(ForeignKey("promise.id"))   # set once published
    first_seen: Mapped[dt.date] = mapped_column(Date)


class AiCall(Base):
    """Cache and cost log: each (task, input) is sent to the model once."""
    __tablename__ = "ai_call"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    task: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(60))
    output: Mapped[dict] = mapped_column(JSON)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    searches: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
