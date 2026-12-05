"""Time grouping for boards, lists and Gantt timelines.

Zoom levels: month, quarter, fy (Australian financial year Jul-Jun),
year, term (parliamentary term) and decade.
"""
from __future__ import annotations

import datetime as dt
from collections import OrderedDict
from dataclasses import dataclass

ZOOMS = ["month", "quarter", "fy", "year", "term", "decade"]
DATE_FIELDS = ["made_on", "deadline", "delivered_on", "last_change"]


@dataclass(frozen=True)
class Term:
    id: int
    label: str
    start: dt.date
    end: dt.date | None


def period_key(d: dt.date, zoom: str, terms: list[Term] | None = None) -> tuple[str, str]:
    """Return (sortable key, human label) for the period containing d."""
    if zoom == "month":
        return f"{d.year:04d}-{d.month:02d}", d.strftime("%b %Y")
    if zoom == "quarter":
        q = (d.month - 1) // 3 + 1
        return f"{d.year:04d}-Q{q}", f"Q{q} {d.year}"
    if zoom == "fy":
        end_year = d.year + 1 if d.month >= 7 else d.year
        return f"FY{end_year:04d}", f"FY{str(end_year)[2:]} ({end_year - 1}–{str(end_year)[2:]})"
    if zoom == "year":
        return f"{d.year:04d}", str(d.year)
    if zoom == "decade":
        dec = d.year - d.year % 10
        return f"{dec:04d}s", f"{dec}s"
    if zoom == "term":
        for t in sorted(terms or [], key=lambda t: t.start):
            if t.start <= d and (t.end is None or d < t.end):
                return t.start.isoformat(), t.label
        return "0000", "Before tracked terms"
    raise ValueError(f"unknown zoom {zoom!r}; use one of {ZOOMS}")


def to_year_fraction(d: dt.date) -> float:
    start = dt.date(d.year, 1, 1)
    days = (dt.date(d.year + 1, 1, 1) - start).days
    return d.year + (d - start).days / days


def group(items: list[dict], date_field: str, zoom: str, terms: list[Term] | None = None,
          sort: str = "newest") -> "OrderedDict[str, dict]":
    """Group promise dicts into periods. Items lacking the date go into 'No date'."""
    buckets: dict[str, dict] = {}
    for it in items:
        d = it.get(date_field)
        if d is None:
            key, label = "~none", "No date"
        else:
            key, label = period_key(d, zoom, terms)
        buckets.setdefault(key, {"key": key, "label": label, "items": []})["items"].append(it)
    for b in buckets.values():
        b["items"].sort(key=SORTS[sort][0], reverse=SORTS[sort][1])
        b["counts"] = count_by_status(b["items"])
    return OrderedDict(sorted(buckets.items(), key=lambda kv: kv[0], reverse=True))


def count_by_status(items: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for it in items:
        out[it["status"]] = out.get(it["status"], 0) + 1
    return out


_FAR = dt.date(9999, 1, 1)
SORTS = {
    "newest": (lambda i: i.get("made_on") or dt.date.min, True),
    "oldest": (lambda i: i.get("made_on") or _FAR, False),
    "deadline": (lambda i: i.get("deadline") or _FAR, False),
    "overdue": (lambda i: i.get("days_overdue") or 0, True),
    "cost": (lambda i: i.get("cost_aud") or 0, True),
    "reliability": (lambda i: i.get("confidence") or 0, True),
    "recently_moved": (lambda i: i.get("last_change") or dt.date.min, True),
}


def gantt_rows(items: list[dict], today: dt.date) -> list[dict]:
    """Bars run from promise date to delivery (or today if open)."""
    rows = []
    for it in items:
        end = it.get("delivered_on") or today
        rows.append({
            "id": it["id"], "title": it["title"], "lane": it.get("portfolio"), "status": it["status"],
            "start": to_year_fraction(it["made_on"]), "end": to_year_fraction(end),
            "deadline": to_year_fraction(it["deadline"]) if it.get("deadline") else None,
            "milestones": [{"type": m["type"], "x": to_year_fraction(m["date"]), "label": m.get("label")}
                           for m in it.get("milestones", [])],
        })
    return rows


def _period_start(d: dt.date, zoom: str) -> dt.date:
    if zoom == "month":
        return d.replace(day=1)
    if zoom == "quarter":
        return dt.date(d.year, 3 * ((d.month - 1) // 3) + 1, 1)
    if zoom == "fy":
        return dt.date(d.year if d.month >= 7 else d.year - 1, 7, 1)
    if zoom == "year":
        return dt.date(d.year, 1, 1)
    if zoom == "decade":
        return dt.date(d.year - d.year % 10, 1, 1)
    raise ValueError(zoom)


def _next_period(d: dt.date, zoom: str) -> dt.date:
    if zoom == "month":
        return dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    if zoom == "quarter":
        m = d.month + 3
        return dt.date(d.year + (m > 12), (m - 1) % 12 + 1, 1)
    if zoom in ("fy", "year"):
        return d.replace(year=d.year + 1)
    return d.replace(year=d.year + 10)


def ticks(start: dt.date, end: dt.date, zoom: str, terms: list[Term] | None = None) -> list[dict]:
    """Ticks at real period boundaries (1 Jan, 1 Jul for financial years, decade starts, term starts)."""
    if zoom == "term":
        # only terms that overlap the range (a term that ended the day this range starts is left out)
        out = [{"key": t.start.isoformat(), "label": t.label, "x": to_year_fraction(max(t.start, start))}
               for t in sorted(terms or [], key=lambda t: t.start) if (t.end or end) > start and t.start <= end]
        return out
    out, d = [], _period_start(start, zoom)
    while d <= end:
        key, label = period_key(d, zoom, terms)
        out.append({"key": key, "label": label, "x": to_year_fraction(d)})
        d = _next_period(d, zoom)
    return out
