"""Ingestion adapters, one per source type in the spec's 'Data sources' table.

Endpoints and field names marked VERIFY were written from public
documentation but could not be called from the build environment; run
`python -m ptracker.cli probe <adapter>` against the live site and adjust
config/sources.toml if a field name differs.
"""
from __future__ import annotations

import os
import datetime as dt
import csv
import io
import json
import re
import zipfile
from pathlib import Path
from urllib.parse import urlparse, urlencode, urljoin

import feedparser
import httpx
from bs4 import BeautifulSoup

from ..models import Independence, SourceKind
from .base import (USER_AGENT, Batch, source_kind_for_url, DonationRecord, Fetcher, InstrumentRecord, MetricRecord, PartyReturnRecord,
                   PromiseRecord, SourceRecord, parse_date)

ROOT = Path(__file__).resolve().parents[2]   # repository root, for CSVs kept in config/
REGISTRY: dict[str, type["Adapter"]] = {}


def register(cls):
    REGISTRY[cls.name] = cls
    return cls


class Adapter:
    name = "base"

    def __init__(self, cfg: dict, fetcher: Fetcher):
        self.cfg, self.f = cfg, fetcher

    def run(self) -> Batch:
        raise NotImplementedError


# ---------------------------------------------------------------- legislation
@register
class FederalLegislation(Adapter):
    """Federal Register of Legislation OData API (no key needed).

    VERIFY: base path and field names (id, name, collection, makingDate,
    isInForce, isPrincipal) against the OpenAPI document at the API root.
    """
    name = "federal_legislation"

    def run(self) -> Batch:
        b = Batch(self.name)
        base = self.cfg.get("base_url", "https://api.prod.legislation.gov.au/v1/titles")
        params = {"$top": str(self.cfg.get("top", 100)), "$orderby": "makingDate desc"}
        if self.cfg.get("since"):
            params["$filter"] = f"makingDate ge {self.cfg['since']}"
        raw = self.f.get(f"{base}?{urlencode(params)}", fixture=self.cfg.get("fixture"), batch=b)
        if raw is None:
            return b
        for t in json.loads(raw).get("value", []):
            tid = t.get("id")
            name = t.get("name") or t.get("title") or ""
            made = parse_date(t.get("makingDate"))
            url = f"https://www.legislation.gov.au/{tid}/latest/text"
            coll = (t.get("collection") or "").lower()
            b.instruments.append(InstrumentRecord("FED", "act" if coll == "act" else "instrument", tid, name, url,
                                                  stage="In force" if t.get("isInForce") else "Not in force",
                                                  passed_on=made))
            b.sources.append(SourceRecord(url=url, title=name, kind=SourceKind.LEGISLATION,
                                          independence=Independence.INDEPENDENT, jurisdiction="FED",
                                          publisher="Federal Register of Legislation", published_at=made,
                                          text_for_matching=name))
        return b


@register
class AphBills(Adapter):
    """Bills before the federal Parliament, scraped from the APH bills search.

    Each result links to .../Bills_Search_Results/Result?bId=<id>. VERIFY the
    result markup; selectors are kept loose (anchor by bId, read the text block).
    """
    name = "aph_bills"
    BASE = "https://www.aph.gov.au"

    def run(self) -> Batch:
        b = Batch(self.name)
        url = self.cfg.get("url", self.BASE + "/Parliamentary_Business/Bills_Legislation/Bills_Search_Results"
                                              "?st=1&sr=1&q=&ito=1&expand=False&drvH=7&drt=2&pnu=48&pnuH=48&f=12%2F11%2F2022&to=")
        raw = self.f.get(url, fixture=self.cfg.get("fixture"), batch=b)
        if raw is None:
            return b
        soup = BeautifulSoup(raw, "lxml")
        seen = set()
        for a in soup.select("a[href*='bId=']"):
            bid = re.search(r"bId=([A-Za-z0-9]+)", a["href"]).group(1)
            if bid in seen:
                continue
            seen.add(bid)
            block = a.find_parent(["li", "tr", "div"]) or a
            text = " ".join(block.get_text(" ", strip=True).split())
            intro = re.search(r"Date\s*:?\s*(\d{1,2}\s+\w+\s+\d{4}|\d{2}/\d{2}/\d{4})", text)
            status = re.search(r"Status\s*:?\s*([A-Za-z ]+?)(?:\s{2}|Portfolio|Date|Summary|$)", text)
            full = urljoin(self.BASE, a["href"])
            title = a.get_text(" ", strip=True)
            stage = status.group(1).strip() if status else None
            b.instruments.append(InstrumentRecord("FED", "bill", bid, title, full, stage=stage,
                                                  introduced_on=parse_date(intro.group(1)) if intro else None,
                                                  passed_on=parse_date(intro.group(1)) if stage and "Act" in stage else None))
            b.sources.append(SourceRecord(url=full, title=title, kind=SourceKind.LEGISLATION,
                                          independence=Independence.INDEPENDENT, jurisdiction="FED",
                                          publisher="Parliament of Australia",
                                          published_at=parse_date(intro.group(1)) if intro else None,
                                          text_for_matching=text))
        return b


@register
class StateBillsHtml(Adapter):
    """Generic bill-list scraper for state/territory parliaments (formats differ).

    Config per parliament: jurisdiction, url, item (CSS), title (CSS), link (CSS),
    date (CSS, optional), status (CSS, optional). Set selectors per site.
    """
    name = "state_bills"

    def run(self) -> Batch:
        b = Batch(self.name)
        for p in self.cfg.get("parliaments", []):
            raw = self.f.get(p["url"], fixture=p.get("fixture"), batch=b)
            if raw is None:
                continue
            soup = BeautifulSoup(raw, "lxml")
            for item in soup.select(p["item"]):
                t, a = item.select_one(p["title"]), item.select_one(p["link"])
                if not t or not a:
                    continue
                d = item.select_one(p["date"]) if p.get("date") else None
                st = item.select_one(p["status"]) if p.get("status") else None
                url = urljoin(p["url"], a.get("href"))
                title = t.get_text(" ", strip=True)
                stage = st.get_text(" ", strip=True) if st else None
                date = parse_date(d.get_text(" ", strip=True)) if d else None
                b.instruments.append(InstrumentRecord(p["jurisdiction"], "bill", url.rsplit("/", 1)[-1] or title,
                                                      title, url, stage=stage, introduced_on=date,
                                                      passed_on=date if stage and "assent" in stage.lower() else None))
                b.sources.append(SourceRecord(url=url, title=title, kind=SourceKind.LEGISLATION,
                                              independence=Independence.INDEPENDENT, jurisdiction=p["jurisdiction"],
                                              publisher=p.get("publisher"), published_at=date,
                                              text_for_matching=title))
        return b


@register
class UpcomingChanges(Adapter):
    """Hand-checked list of bills before parliament and laws or changes that start soon.

    One CSV (config path), columns: Jurisdiction, Kind (bill | change), Title, Stage, Introduced,
    Passed, Starts, Summary, Source, Checked, Promise (optional promise ID it would deliver).
    The automatic bill sources (aph_bills, state_bills) add to the same list as they are switched on.
    """
    name = "upcoming"
    owns_types = ("bill", "change", "plan")

    def run(self) -> Batch:
        b = Batch(self.name)
        path = ROOT / self.cfg["path"]
        for row in csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"))):
            title = (row.get("Title") or "").strip()
            if not title:
                continue
            jur, kind = row["Jurisdiction"].strip().upper(), (row.get("Kind") or "bill").strip().lower()
            url = (row.get("Source") or "").strip() or None
            ext = "csv:" + re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:80]
            g = lambda k: parse_date(row[k]) if (row.get(k) or "").strip() else None  # noqa: E731
            b.instruments.append(InstrumentRecord(jur, kind, ext, title, url, stage=(row.get("Stage") or "").strip() or None,
                                                  introduced_on=g("Introduced"), passed_on=g("Passed"),
                                                  starts_on=g("Starts"), summary=(row.get("Summary") or "").strip() or None,
                                                  checked_on=g("Checked"),
                                                  promise_ref=(row.get("Promise") or "").strip() or None))
            if url:
                b.sources.append(SourceRecord(url=url, title=title, kind=SourceKind.LEGISLATION if kind == "bill" else SourceKind.NEWS,
                                              independence=Independence.INDEPENDENT, jurisdiction=jur,
                                              published_at=g("Introduced") or g("Passed"), text_for_matching=title))
        return b


RELATIONS = ("keeps", "partly", "breaks", "not-promised")


@register
class MajorChanges(Adapter):
    """Hand-checked list of major decisions a government has made, promised or not.

    One CSV (config path), columns: Jurisdiction, Date, Title, Summary, Relation (keeps | partly | breaks |
    not-promised), Promise (source_ref such as qld-2024:no-new-stadium, optional), Source, Checked.
    Relation describes the decision against the governing party's own election promises; "not-promised"
    means no matching election promise was found, which the page says in those words.
    """
    name = "changes"
    owns_types = ("decision",)

    def run(self) -> Batch:
        b = Batch(self.name)
        for row in csv.DictReader(io.StringIO((ROOT / self.cfg["path"]).read_text(encoding="utf-8-sig"))):
            title = (row.get("Title") or "").strip()
            if not title:
                continue
            rel = (row.get("Relation") or "not-promised").strip().lower()
            if rel not in RELATIONS:
                raise ValueError(f"changes: unknown Relation {rel!r} for {title!r}")
            jur, url, when = row["Jurisdiction"].strip().upper(), (row.get("Source") or "").strip() or None, parse_date(row["Date"])
            ext = "csv:" + when.isoformat() + "-" + re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:70]
            b.instruments.append(InstrumentRecord(jur, "decision", ext, title, url, passed_on=when,
                                                  summary=(row.get("Summary") or "").strip() or None,
                                                  checked_on=parse_date(row["Checked"]) if (row.get("Checked") or "").strip() else None,
                                                  promise_ref=(row.get("Promise") or "").strip() or None, relation=rel))
            if url:
                b.sources.append(SourceRecord(url=url, title=title, kind=SourceKind.NEWS, independence=Independence.INDEPENDENT,
                                              jurisdiction=jur, published_at=when, text_for_matching=title))
        return b


@register
class RedditLeads(Adapter):
    """Uses community subreddits only to FIND articles: it takes the outside link each post points to.

    Nothing written on Reddit is stored or shown: no post text, comments, scores or usernames. A link is kept
    only if it points to a site on the allow-list (news outlets, parliaments, government, courts, data
    publishers). The article then goes through the same matching, reliability scoring and (when switched on)
    AI reading as any other source, so a link found on Reddit is weighed exactly like one found anywhere else.
    """
    name = "reddit_leads"

    def run(self) -> Batch:
        b = Batch(self.name)
        allowed = tuple(d.lower() for d in self.cfg.get("allowed_domains", []))
        seen: set[str] = set()
        token = self._token(b)
        for sub in self.cfg.get("subreddits", []):
            for title, link, when in self._posts(sub, token, b):
                if not link or link in seen:
                    continue
                host = urlparse(link).netloc.lower().removeprefix("www.")
                if not any(host == d or host.endswith("." + d) for d in allowed):
                    continue   # self posts, images, videos, unknown sites: not leads
                seen.add(link)
                kind, ind = source_kind_for_url(link)
                # the post title stands in until the article itself is read; it is used for matching only
                b.sources.append(SourceRecord(url=link, title=title, kind=kind, independence=ind,
                                              published_at=when, text_for_matching=title))
        return b

    def _token(self, b: Batch) -> str | None:
        """Reddit's robots.txt turns away automated readers, so posts are read only through Reddit's own API,
        with an app the site owner registers (REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET). Without it: skipped."""
        cid, secret = os.environ.get("REDDIT_CLIENT_ID"), os.environ.get("REDDIT_CLIENT_SECRET")
        if not (cid and secret):
            b.errors.append("reddit_leads: skipped; REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET not set")
            return None
        if self.f.offline:
            return "offline"
        r = httpx.post("https://www.reddit.com/api/v1/access_token", auth=(cid, secret),
                       data={"grant_type": "client_credentials"}, headers={"User-Agent": USER_AGENT}, timeout=30)
        if r.status_code != 200:
            b.errors.append(f"reddit_leads: sign-in refused ({r.status_code})")
            return None
        return r.json().get("access_token")

    def _posts(self, sub: str, token: str | None, b: Batch):
        if token is None:
            return
        if token == "offline":
            raw = self.f.get(f"reddit:{sub}", fixture=f"reddit_{sub}.json", batch=b)
        else:
            r = httpx.get(f"https://oauth.reddit.com/r/{sub}/new", params={"limit": self.cfg.get("max", 50), "raw_json": 1},
                          headers={"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}, timeout=30)
            raw = r.text if r.status_code == 200 else None
            if raw is None:
                b.errors.append(f"reddit_leads: r/{sub} returned {r.status_code}")
        if not raw:
            return
        for c in json.loads(raw).get("data", {}).get("children", []):
            d = c.get("data", {})
            if d.get("is_self") or d.get("over_18"):
                continue
            yield (d.get("title") or "").strip(), d.get("url_overridden_by_dest") or d.get("url"), \
                dt.date.fromtimestamp(d["created_utc"]) if d.get("created_utc") else None


# ------------------------------------------------------------- official data
@register
class AbsSdmx(Adapter):
    """ABS Data API (SDMX). Config: series_id, dataflow, key, start."""
    name = "abs_sdmx"

    def run(self) -> Batch:
        b = Batch(self.name)
        for s in self.cfg.get("series", []):
            url = (f"https://data.api.abs.gov.au/rest/data/{s['dataflow']}/{s['key']}"
                   f"?startPeriod={s.get('start', '2015')}&dimensionAtObservation=AllDimensions")
            raw = self.f.get(url, fixture=s.get("fixture"), batch=b,
                             headers={"Accept": "application/vnd.sdmx.data+json"})
            if raw is None:
                continue
            b.metrics.extend(parse_sdmx_json(json.loads(raw), s["series_id"]))
        return b


def parse_sdmx_json(doc: dict, series_id: str) -> list[MetricRecord]:
    """Parse SDMX-JSON with all dimensions at observation level; picks the TIME_PERIOD dimension."""
    data = doc.get("data", doc)
    dims = data["structures"][0]["dimensions"]["observation"] if "structures" in data else data["structure"]["dimensions"]["observation"]
    t_idx = next(i for i, d in enumerate(dims) if d["id"] == "TIME_PERIOD")
    periods = dims[t_idx]["values"]
    out = []
    for key, val in data["dataSets"][0]["observations"].items():
        parts = key.split(":")
        period = periods[int(parts[t_idx])]["id"]
        date = parse_date(period + "-01" if len(period) == 7 else period + "-01-01" if len(period) == 4 else
                          period.replace("-Q1", "-03-31").replace("-Q2", "-06-30").replace("-Q3", "-09-30").replace("-Q4", "-12-31"))
        if date and val and val[0] is not None:
            out.append(MetricRecord(series_id, date, float(val[0]), period))
    return sorted(out, key=lambda r: r.date)


@register
class CkanCsv(Adapter):
    """data.gov.au (CKAN) dataset -> metric series from a CSV resource.

    Config per dataset: series_id, package (CKAN id), resource_match (substring of
    resource name), date_col, value_col, optional filter {col: value}.
    """
    name = "ckan_csv"

    def run(self) -> Batch:
        b = Batch(self.name)
        api = self.cfg.get("api", "https://data.gov.au/data/api/3/action")
        for ds in self.cfg.get("datasets", []):
            meta = self.f.get(f"{api}/package_show?id={ds['package']}", fixture=ds.get("fixture_meta"), batch=b)
            if meta is None:
                continue
            res = next((r for r in json.loads(meta)["result"]["resources"]
                        if ds["resource_match"].lower() in (r.get("name") or "").lower()), None)
            if not res:
                b.errors.append(f"no resource matching {ds['resource_match']!r} in {ds['package']}")
                continue
            raw = self.f.get(res["url"], fixture=ds.get("fixture_csv"), batch=b)
            if raw is not None:
                b.metrics.extend(rows_to_metrics(raw, ds))
        return b


def rows_to_metrics(raw: bytes, ds: dict) -> list[MetricRecord]:
    out = []
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        if any(row.get(k) != v for k, v in (ds.get("filter") or {}).items()):
            continue
        d = parse_date(row.get(ds["date_col"]))
        v = (row.get(ds["value_col"]) or "").replace(",", "")
        if d and v:
            out.append(MetricRecord(ds["series_id"], d, float(v), row.get(ds.get("label_col", ""), None)))
    return out


@register
class ManualCsv(Adapter):
    """Editor-supplied CSV (e.g. NCVER VOCSTATS export, department dashboard download)."""
    name = "manual_csv"

    def run(self) -> Batch:
        b = Batch(self.name)
        for ds in self.cfg.get("files", []):
            if self.f.offline:
                raw = (self.f.fixture_dir / ds["fixture"]).read_bytes()
            else:
                with open(ds["path"], "rb") as fh:
                    raw = fh.read()
            b.metrics.extend(rows_to_metrics(raw, ds))
        return b


# ------------------------------------------------------------- promise lists
@register
class CommitmentsTable(Adapter):
    """Import promises automatically from an official list of election commitments.

    Federal: the Parliamentary Budget Office's Election Commitments Report (published after
    each election; commitments must be public, specific and material). NSW and Victoria have
    parliamentary budget offices that publish similar election costings. Config per table:
    url (CSV, or XLSX if openpyxl is installed), jurisdiction, made_on (election date), id_prefix,
    columns {party, title, id, portfolio, cost}. VERIFY each table's column names.
    Licence note: the PBO report is CC BY-NC-ND; we store commitment titles as facts with
    attribution and a link, and never republish the report.
    """
    name = "commitments"

    def run(self) -> Batch:
        b = Batch(self.name)
        for t in self.cfg.get("tables", []):
            if "path" in t and not self.f.offline:   # a CSV kept in this repository (e.g. state promises)
                loc = t["path"]
                raw = (ROOT / loc).read_bytes()
            else:
                loc = t["url"]
                raw = self.f.get(loc, fixture=t.get("fixture"), batch=b)
            if raw is None:
                continue
            rows = _table_rows(raw, loc, t.get("sheet"))
            c = {"party": "Party", "title": "Commitment", "id": "ID", "portfolio": "Portfolio", "cost": "Cost",
                 **t.get("columns", {})}
            made = parse_date(t["made_on"])
            for i, row in enumerate(rows):
                title = (row.get(c["title"]) or "").strip()
                party = (row.get(c["party"]) or "").strip()
                if not title or not party:
                    continue
                cost = (row.get(c["cost"]) or "").replace("$", "").replace(",", "").strip()
                try:
                    cost_v = float(cost) * float(t.get("cost_multiplier", 1)) if cost else None
                except ValueError:
                    cost_v = None
                status = (row.get(c.get("status", "Status")) or "").strip() or None
                status_src = (row.get(c.get("status_source", "StatusSource")) or "").strip() or None
                status_date = (row.get(c.get("status_date", "StatusDate")) or "").strip()
                row_made = (row.get(c.get("made_on", "MadeOn")) or "").strip()   # per-row date for historical lists
                row_jur = (row.get(c.get("jurisdiction", "Jurisdiction")) or "").strip().upper()   # per-row override
                b.promises.append(PromiseRecord(
                    row_jur or t["jurisdiction"], party, title[:300], parse_date(row_made) if row_made else made,
                    f"{t.get('id_prefix', 'list')}:{(row.get(c['id']) or i)}".strip(),
                    (row.get(c.get("source", "Source")) or "").strip() or t.get("source_page", loc),
                    (row.get(c["portfolio"]) or None), cost_v,
                    status if status and status_src else None,
                    parse_date(status_date) if status_date else None, status_src,
                    (row.get(c.get("status_note", "StatusNote")) or "").strip() or None,
                    [i.strip() for i in (row.get(c.get("issues", "Issues")) or "").split(";") if i.strip()] or None))
        return b


def _table_rows(raw: bytes, url: str, sheet: str | None) -> list[dict]:
    if raw[:2] == b"PK" and url.lower().split("?")[0].endswith(".xlsx"):
        import openpyxl  # optional dependency
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        ws = wb[sheet] if sheet else wb.active
        it = ws.iter_rows(values_only=True)
        head = [str(h).strip() if h is not None else "" for h in next(it)]
        return [{head[i]: ("" if v is None else str(v)) for i, v in enumerate(r) if i < len(head)} for r in it]
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))


# ------------------------------------------------------------------ donations
RECEIPT_TYPES = [("public funding", "Public funding"), ("election funding", "Public funding"),
                 ("subscription", "Subscription"), ("donation", "Donation"), ("gift", "Donation"),
                 ("loan", "Loan"), ("other", "Other receipt")]


def normalise_receipt_type(raw: str | None) -> str:
    low = (raw or "").lower()
    return next((label for key, label in RECEIPT_TYPES if key in low), "Other receipt")


@register
class DonationRegisters(Adapter):
    """Party receipts from electoral commission registers: the AEC Transparency Register (federal)
    and any state register that exports CSV (e.g. Queensland's Electronic Disclosure System).

    Each register reads two lists:
      receipts  - every itemised receipt: recipient, who it came from, type, amount, year
      returns   - each party's TOTAL receipts per year (total minus itemised = undisclosed)
    Sources: a zip (AEC 'Download All Disclosure Data') or separate CSV URLs. Column and file
    names are configurable because each commission differs. VERIFY before enabling.
    """
    name = "donations"

    def run(self) -> Batch:
        b = Batch(self.name)
        for reg in self.cfg.get("registers", []):
            j = reg.get("jurisdiction", "FED")
            page = reg.get("register_url", "https://transparency.aec.gov.au/")
            receipts_text, returns_text = self._load(reg, b)
            rc = {"recipient": "Recipient Name", "donor": "Received From", "type": "Receipt Type",
                  "amount": "Value", "year": "Financial Year", **reg.get("receipt_columns", {})}
            for row in csv.DictReader(io.StringIO(receipts_text or "")):
                try:
                    amount = float(str(row[rc["amount"]]).replace("$", "").replace(",", ""))
                except (KeyError, ValueError):
                    continue
                donor, recipient = (row.get(rc["donor"]) or "").strip(), (row.get(rc["recipient"]) or "").strip()
                if not donor or not recipient:
                    continue
                b.donations.append(DonationRecord(donor, recipient, amount, (row.get(rc["year"]) or "").strip(), page, j,
                                                  normalise_receipt_type(row.get(rc["type"]))))
            tc = {"recipient": "Name", "total": "Total Receipts", "year": "Financial Year", **reg.get("return_columns", {})}
            for row in csv.DictReader(io.StringIO(returns_text or "")):
                try:
                    total = float(str(row[tc["total"]]).replace("$", "").replace(",", ""))
                except (KeyError, ValueError):
                    continue
                b.party_returns.append(PartyReturnRecord((row.get(tc["recipient"]) or "").strip(),
                                                         (row.get(tc["year"]) or "").strip(), total, j, page))
        return b

    def _load(self, reg: dict, b: Batch) -> tuple[str | None, str | None]:
        if reg.get("zip_url"):
            raw = self.f.get(reg["zip_url"], fixture=reg.get("fixture_zip"), batch=b)
            if raw is None:
                return None, None
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                def member(name):
                    hit = next((n for n in z.namelist() if n.lower().endswith(name.lower())), None)
                    return z.read(hit).decode("utf-8-sig") if hit else None
                return member(reg.get("receipts_file", "Detailed Receipts.csv")), member(reg.get("returns_file", "Party Returns.csv"))
        rec = self.f.get(reg["receipts_url"], fixture=reg.get("fixture_receipts"), batch=b) if reg.get("receipts_url") else None
        ret = self.f.get(reg["returns_url"], fixture=reg.get("fixture_returns"), batch=b) if reg.get("returns_url") else None
        return (rec.decode("utf-8-sig") if rec else None), (ret.decode("utf-8-sig") if ret else None)


# ------------------------------------------------------------ news & releases
@register
class RssFeeds(Adapter):
    """RSS/Atom feeds: news outlets, ministerial releases, auditors, party sites.

    Config per feed: url, kind (news|ministerial_release|audit|party|analysis),
    independence, jurisdiction, publisher. Only metadata and a short feed excerpt
    are stored; public summaries are written by editors (copyright rule).
    """
    name = "rss"

    def run(self) -> Batch:
        b = Batch(self.name)
        for feed in self.cfg.get("feeds", []):
            raw = self.f.get(feed["url"], fixture=feed.get("fixture"), batch=b)
            if raw is None:
                continue
            parsed = feedparser.parse(raw)
            kind = SourceKind(feed.get("kind", "news"))
            ind = Independence(feed.get("independence", "independent"))
            for e in parsed.entries[: feed.get("max", 50)]:
                excerpt = BeautifulSoup(e.get("summary", ""), "lxml").get_text(" ", strip=True)
                words = excerpt.split()
                title = e.get("title", "").strip()
                label = "opinion" if re.search(r"/(opinion|comment)/", e.get("link", "")) else \
                    ("news report" if kind == SourceKind.NEWS else None)
                b.sources.append(SourceRecord(
                    url=e.get("link"), title=title,
                    kind=SourceKind.OPINION if label == "opinion" else kind, independence=ind,
                    jurisdiction=feed.get("jurisdiction"), publisher=feed.get("publisher"),
                    published_at=parse_date(e.get("published") or e.get("updated")),
                    author=e.get("author"), feed_excerpt=" ".join(words[:40]), label=label,
                    text_for_matching=f"{title}. {excerpt}"))
        return b
