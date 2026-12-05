"""Context checks: did comparable places see the same change over the same period?

Used when a claim credits or blames a government for a change in a measure (inflation, unemployment...).
If peers moved the same way by a similar amount, timing alone can't show that the government caused it.
Pure arithmetic on official series; no AI.
"""
from __future__ import annotations

import datetime as dt
import tomllib
from pathlib import Path

from sqlalchemy.orm import Session

from . import models as m

ROOT = Path(__file__).resolve().parent.parent


def indicators(path: Path | None = None) -> dict[str, dict]:
    with open(path or ROOT / "config" / "indicators.toml", "rb") as fh:
        return {i["id"]: i for i in tomllib.load(fh).get("indicator", [])}


def _value_at(series: m.MetricSeries, when: dt.date) -> float | None:
    pts = [p for p in series.points if p.date <= when]
    return pts[-1].value if pts else None


def change(series: m.MetricSeries, start: dt.date, end: dt.date) -> float | None:
    a, b = _value_at(series, start), _value_at(series, end)
    return None if a is None or b is None else b - a


def check(s: Session, indicator_id: str | None, end: dt.date, months: int = 24,
          ind: dict[str, dict] | None = None) -> dict | None:
    """Compare the change in an indicator with its peers over the `months` before `end`."""
    ind = ind if ind is not None else indicators()
    cfg = ind.get(indicator_id or "")
    if not cfg:
        return None
    home = s.get(m.MetricSeries, cfg["series"])
    if home is None or not home.points:
        return None
    start = end - dt.timedelta(days=round(months * 30.44))
    own = change(home, start, end)
    if own is None:
        return None
    peers = []
    for pid in cfg.get("peers", []):
        ser = s.get(m.MetricSeries, pid)
        ch = change(ser, start, end) if ser else None
        if ch is not None:
            peers.append({"id": pid, "name": ser.name, "change": round(ch, 2)})
    period = f"{start:%b %Y} to {end:%b %Y}"
    base = {"indicator": indicator_id, "name": cfg["name"], "period": period, "change": round(own, 2), "peers": peers}
    if not peers:
        return base | {"verdict": "no_peers", "note": f"{cfg['name']} changed by {own:+.1f} over {period}. "
                       "No comparison with other places is loaded yet, so this can't separate local from wider causes."}
    similar = [p for p in peers if p["change"] * own > 0 and abs(p["change"]) >= 0.5 * abs(own)]
    if len(similar) * 2 >= len(peers):
        return base | {"verdict": "wider_trend", "note": (
            f"{cfg['name']} changed by {own:+.1f} over {period}; {len(similar)} of {len(peers)} comparable places "
            "saw a similar change over the same period. Timing alone doesn't show this government caused it.")}
    return base | {"verdict": "differs", "note": (
        f"{cfg['name']} changed by {own:+.1f} over {period}, unlike most comparable places. That is consistent "
        "with a local cause but doesn't prove one.")}
