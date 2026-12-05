"""Match fetched sources to promises.

Cheap and explainable first: phrase hits on each promise's keywords and
program names, plus word overlap with the title. An optional embedding
function can be plugged in (e.g. pgvector + a sentence model) via
`set_embedder`. A match only becomes evidence once the automatic rules confirm it; when the AI
reader is on, it reads each shortlisted article and decides whether it is really about the promise.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from .models import Promise, SourceKind

STOP = set("""a an and are as at be by for from has have in into is it its of on or that the this to was
were will with new government labor liberal says said""".split())

CANCEL_PATTERNS = [r"\bwill not (?:proceed|go ahead)\b", r"\bscrap(?:ped|s)?\b", r"\bdump(?:ed|s)?\b",
                   r"\babandon(?:ed|s)?\b", r"\bshelv(?:ed|es)\b", r"\bdropp(?:ed)\b", r"\bbroken promise\b"]
SHORTFALL_PATTERNS = [r"\bfell short\b", r"\bmissed (?:the|its) target\b", r"\bweakest\b", r"\bdeclin(?:e|ed|ing)\b",
                      r"\bfewer\b", r"\bdelay(?:ed|s)?\b"]

MATCH_THRESHOLD = 0.35

_embedder: Callable[[str, str], float] | None = None


def set_embedder(fn: Callable[[str, str], float] | None) -> None:
    """fn(source_text, promise_text) -> cosine similarity in [0, 1]."""
    global _embedder
    _embedder = fn


def tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9$]+", text.lower()) if w not in STOP and len(w) > 2}


@dataclass
class Match:
    promise_id: str
    score: float
    reasons: list[str]
    stance: str
    layer: int


def layer_for(kind: SourceKind) -> int:
    if kind == SourceKind.LEGISLATION:
        return 1
    if kind in {SourceKind.OFFICIAL_DATA, SourceKind.AUDIT}:
        return 2
    return 3


def detect_stance(text: str, kind: SourceKind) -> str:
    low = text.lower()
    if kind in {SourceKind.MINISTERIAL_RELEASE, SourceKind.LEGISLATION, SourceKind.NEWS} and \
            any(re.search(p, low) for p in CANCEL_PATTERNS):
        return "cancellation"
    if any(re.search(p, low) for p in SHORTFALL_PATTERNS):
        return "contradicts"
    return "context"


def score_against(text: str, p: Promise) -> tuple[float, list[str]]:
    low = text.lower()
    reasons, score = [], 0.0
    for kw in p.keywords or []:
        if kw.lower() in low:
            score += 0.45
            reasons.append(f"phrase '{kw}'")
    pt, st = tokens(p.title), tokens(text)
    if pt:
        overlap = len(pt & st) / len(pt)
        if overlap:
            score += 0.4 * overlap
            reasons.append(f"title overlap {overlap:.0%}")
    if _embedder is not None:
        sim = _embedder(text, p.title)
        score += 0.3 * sim
        reasons.append(f"embedding {sim:.2f}")
    return min(score, 1.0), reasons


def match(text: str, kind: SourceKind, promises: list[Promise], jurisdiction: str | None = None,
          threshold: float = MATCH_THRESHOLD) -> list[Match]:
    out = []
    for p in promises:
        if jurisdiction and p.jurisdiction_code != jurisdiction:
            continue
        s, why = score_against(text, p)
        if s >= threshold:
            out.append(Match(p.id, round(s, 2), why, detect_stance(text, kind), layer_for(kind)))
    return sorted(out, key=lambda m: m.score, reverse=True)
