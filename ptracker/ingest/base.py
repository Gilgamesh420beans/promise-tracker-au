"""Shared plumbing for every ingestion adapter.

Each adapter: fetch() -> raw payloads (stored for audit), parse() -> records.
Fetching respects robots.txt, identifies itself, rate-limits per host, and
can run fully offline from fixture files (PT_OFFLINE=1 or offline=True).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import time
import urllib.robotparser
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import httpx

from ..db import DATA_DIR
from ..models import Independence, SourceKind

USER_AGENT = os.environ.get("PT_USER_AGENT", "PromiseTrackerAU/1.0 (+https://promise-tracker-au.adrianjih01.workers.dev; promisetrackerau@gmail.com)")
RAW_DIR = Path(os.environ.get("PT_RAW_DIR", DATA_DIR / "raw"))
MIN_SECONDS_BETWEEN_REQUESTS = float(os.environ.get("PT_RATE_LIMIT", "2"))


@dataclass
class SourceRecord:
    """A piece of evidence, before it is written to the database."""
    url: str
    title: str
    kind: SourceKind
    independence: Independence
    jurisdiction: str | None = None
    publisher: str | None = None
    published_at: dt.date | None = None
    author: str | None = None
    feed_excerpt: str | None = None      # internal only; never republished
    label: str | None = None
    links_to_data: bool = False
    method_explained: bool = False
    text_for_matching: str = ""


@dataclass
class InstrumentRecord:
    jurisdiction: str
    type: str                 # bill | act | program | budget_measure
    external_id: str
    title: str
    url: str | None = None
    stage: str | None = None
    introduced_on: dt.date | None = None
    passed_on: dt.date | None = None
    commenced_on: dt.date | None = None
    starts_on: dt.date | None = None
    summary: str | None = None
    checked_on: dt.date | None = None
    promise_ref: str | None = None
    relation: str | None = None


@dataclass
class MetricRecord:
    series_id: str
    date: dt.date
    value: float
    label: str | None = None


@dataclass
class DonationRecord:
    donor_name: str
    recipient_name: str
    amount_aud: float
    financial_year: str
    register_url: str | None = None
    jurisdiction: str = "FED"
    receipt_type: str = "Donation"


@dataclass
class PartyReturnRecord:
    recipient_name: str
    financial_year: str
    total_receipts: float
    jurisdiction: str = "FED"
    register_url: str | None = None


@dataclass
class PromiseRecord:
    """A promise imported from an official list (e.g. PBO Election Commitments Report)."""
    jurisdiction: str
    party_name: str
    title: str
    made_on: "dt.date"
    external_id: str
    source_url: str
    portfolio: str | None = None
    cost_aud: float | None = None
    # Optional starting status from initial research, only used with a source that shows it
    status: str | None = None
    status_date: "dt.date | None" = None
    status_source: str | None = None
    status_note: str | None = None
    issues: list | None = None        # issue ids, if the list sets them (else tagged automatically)


@dataclass
class Batch:
    adapter: str
    sources: list[SourceRecord] = field(default_factory=list)
    instruments: list[InstrumentRecord] = field(default_factory=list)
    metrics: list[MetricRecord] = field(default_factory=list)
    donations: list[DonationRecord] = field(default_factory=list)
    promises: list[PromiseRecord] = field(default_factory=list)
    party_returns: list[PartyReturnRecord] = field(default_factory=list)
    raw: list[dict] = field(default_factory=list)   # {url, status, hash, path}
    errors: list[str] = field(default_factory=list)


class Fetcher:
    """Polite HTTP client with robots.txt checks, rate limiting and raw storage."""

    def __init__(self, adapter: str, offline: bool | None = None, fixture_dir: Path | None = None):
        self.adapter = adapter
        self.offline = offline if offline is not None else os.environ.get("PT_OFFLINE") == "1"
        self.fixture_dir = fixture_dir
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._last: dict[str, float] = {}
        self.client = None if self.offline else httpx.Client(
            headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True)

    def allowed(self, url: str) -> bool:
        host = urlparse(url)
        base = f"{host.scheme}://{host.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.client.get(base + "/robots.txt")
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except httpx.HTTPError:
                rp.parse([])
            self._robots[base] = rp
        return self._robots[base].can_fetch(USER_AGENT, url)

    def get(self, url: str, fixture: str | None = None, headers: dict | None = None,
            batch: Batch | None = None) -> bytes | None:
        if self.offline:
            if not (fixture and self.fixture_dir):
                raise RuntimeError(f"offline mode needs a fixture for {url}")
            content = (self.fixture_dir / fixture).read_bytes()
            status = 200
        else:
            if not self.allowed(url):
                if batch:
                    batch.errors.append(f"robots.txt disallows {url}")
                return None
            host = urlparse(url).netloc
            wait = MIN_SECONDS_BETWEEN_REQUESTS - (time.time() - self._last.get(host, 0))
            if wait > 0:
                time.sleep(wait)
            r = self.client.get(url, headers=headers)
            self._last[host] = time.time()
            status, content = r.status_code, r.content
            if status >= 400:
                if batch:
                    batch.errors.append(f"HTTP {status} for {url}")
                return None
        digest = hashlib.sha256(content).hexdigest()
        path = RAW_DIR / self.adapter / f"{digest[:2]}" / f"{digest}.bin"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(content)
        if batch is not None:
            batch.raw.append({"url": url, "status": status, "hash": digest, "path": str(path)})
        return content


def parse_date(value: str | None) -> dt.date | None:
    if not value:
        return None
    value = value.strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%d %b %Y", "%d %B %Y",
                "%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z"):
        try:
            return dt.datetime.strptime(value[:len(value)], fmt).date()
        except ValueError:
            continue
    try:
        return dt.date.fromisoformat(value[:10])
    except ValueError:
        return None


# Independent auditors and statistics agencies sit on gov.au but are not the minister's own voice.
AUDITORS = {"anao.gov.au", "qao.qld.gov.au", "audit.vic.gov.au", "audit.nsw.gov.au", "audit.wa.gov.au",
            "audit.sa.gov.au", "audit.tas.gov.au", "audit.act.gov.au", "ago.nt.gov.au"}
STATS = {"abs.gov.au", "aihw.gov.au", "ncver.edu.au", "aec.gov.au", "transparency.aec.gov.au"}


def source_kind_for_url(url: str) -> tuple[SourceKind, Independence]:
    """Best guess at what kind of source a URL is, from its host alone."""
    host = url.split("/")[2].lower() if "//" in url else url.lower()
    if host.removeprefix("www.") in AUDITORS or host.endswith("pbo.gov.au"):
        return SourceKind.AUDIT, Independence.INDEPENDENT
    if host.removeprefix("www.") in STATS:
        return SourceKind.OFFICIAL_DATA, Independence.STATISTICAL_AGENCY
    if host.endswith("legislation.gov.au") or host.startswith("legislation.") or ".legislation." in host:
        return SourceKind.LEGISLATION, Independence.INDEPENDENT
    if "parliament" in host or host.startswith("hansard"):
        return SourceKind.LEGISLATION if "legislation" in host else SourceKind.MINISTERIAL_RELEASE, Independence.MINISTER
    if host.endswith("gov.au") or host in ("arr.news", "www.miragenews.com", "miragenews.com"):   # incl. republished releases
        return SourceKind.MINISTERIAL_RELEASE, Independence.MINISTER
    if host.endswith("wikipedia.org"):   # encyclopedia summary of the public record: a pointer, not a primary source
        return SourceKind.ANALYSIS, Independence.INDEPENDENT
    if any(p in host for p in ("alp.org.au", "liberal.org.au", "clp.org.au", "lnp.org.au", "actlabor")):
        return SourceKind.PARTY, Independence.PARTY
    return SourceKind.NEWS, Independence.INDEPENDENT
