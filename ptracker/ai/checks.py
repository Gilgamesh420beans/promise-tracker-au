"""Code checks that don't trust the model.

* Masking: party and politician names are replaced with neutral labels ("Party A", "Politician 2")
  before the model judges tone or claims, so its answer can't lean on what it thinks of a party.
  Labels are shuffled per article, so "Party A" is not always the same party.
* Quote check: every finding must come with a quote, and the quote must really be in the text.
  Findings whose quote isn't there are dropped (the model made it up or misread it).
"""
from __future__ import annotations

import random
import re
import unicodedata
from dataclasses import dataclass, field

from bs4 import BeautifulSoup

MAX_QUOTE_WORDS = 40


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "")
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = t.replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", t).strip().lower()


def quote_in(quote: str, text: str) -> bool:
    q = norm(quote).strip(" .\"'")
    if not q or len(q.split()) > MAX_QUOTE_WORDS or len(q) < 12:
        return False
    return q in norm(text)


def short(text: str, words: int = 25) -> str:
    w = (text or "").split()
    return " ".join(w[:words]) + ("…" if len(w) > words else "")


def article_text(html: bytes | str) -> str:
    """Main text of a news page: paragraphs inside <article> (or the page), minus navigation."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form", "figure"]):
        tag.decompose()
    root = soup.find("article") or soup.find("main") or soup.body or soup
    paras = [p.get_text(" ", strip=True) for p in root.find_all("p")]
    return "\n".join(p for p in paras if len(p.split()) >= 6)


@dataclass
class Masker:
    """Replace names with labels; map labels in answers back to party ids."""
    parties: dict[str, list[str]]                 # party_id -> aliases
    people: dict[str, str] = field(default_factory=dict)   # person name -> party_id
    seed: int = 0
    labels: dict[str, str] = field(default_factory=dict)    # label -> party_id
    display: dict[str, str] = field(default_factory=dict)   # label -> name to show readers
    party_names: dict[str, str] = field(default_factory=dict)  # party_id -> short name
    originals: dict[str, set] = field(default_factory=dict)     # label -> the names it replaced
    _subs: list[tuple[re.Pattern, str]] = field(default_factory=list)

    def __post_init__(self):
        ids = sorted(self.parties)
        random.Random(self.seed).shuffle(ids)
        party_label = {}
        for i, pid in enumerate(ids):
            lab = f"Party {chr(65 + i)}" if i < 26 else f"Party {i}"
            party_label[pid] = lab
            self.labels[lab] = pid
            self.display[lab] = self.party_names.get(pid, pid)
        pairs = []
        for pid, aliases in self.parties.items():
            for a in aliases:
                if len(a) >= 3:
                    pairs.append((a, party_label[pid]))
        for j, (name, pid) in enumerate(sorted(self.people.items())):
            lab = f"Politician {j + 1} ({party_label.get(pid, 'unknown party')})"
            self.display[lab] = name
            pairs.append((name, lab))
            surname = name.split()[-1]
            if len(surname) >= 4:
                pairs.append((surname, lab))
        for name, lab in pairs:
            self.originals.setdefault(lab, set()).add(name)
        # Longest first so "Liberal National Party" is replaced before "Liberal"
        for name, lab in sorted(pairs, key=lambda x: -len(x[0])):
            self._subs.append((re.compile(r"(?<![\w])" + re.escape(name) + r"(?![\w])", re.I), lab))

    def mask(self, text: str) -> str:
        for pat, lab in self._subs:
            text = pat.sub(lab, text)
        return text

    def relabel(self, text: str | None) -> str | None:
        """Put real names back into the model's own words (notes, summaries) for display."""
        if not text:
            return text
        for lab in sorted(self.display, key=len, reverse=True):
            text = text.replace(lab, self.display[lab])
        return text

    def unmask(self, quote: str, original: str) -> str | None:
        """The original wording of a quote the model copied from the masked text."""
        return unmask_quote(quote, original, self.originals)

    def party(self, label: str | None) -> str | None:
        if not label:
            return None
        lab = re.match(r"(Party [A-Z0-9]+)", label.strip())
        return self.labels.get(lab.group(1)) if lab else None


LABEL_RE = re.compile(r"Party [A-Z0-9]+|Politician \d+ \([^)]*\)")


def _flex(piece: str) -> str:
    out = []
    for ch in piece:
        if ch.isspace():
            out.append(r"\s+")
        elif ch in "'’‘":
            out.append("['’‘]")
        elif ch in '"“”':
            out.append('["“”]')
        elif ch in "-–—":
            out.append("[-–—]")
        else:
            out.append(re.escape(ch))
    return "".join(out)


def unmask_quote(quote: str, original: str, originals: dict[str, set] | None = None) -> str | None:
    """Find the original wording of a quote the model gave from masked text (labels in place of names)."""
    q = re.sub(r"\s+", " ", (quote or "").strip().strip("\"'"))
    if not q:
        return None
    parts = re.split(f"({LABEL_RE.pattern})", q)
    pattern = ""
    for i, part in enumerate(parts):
        if i % 2:   # a label: any of the names it stood for
            names = sorted((originals or {}).get(part, set()), key=len, reverse=True)
            pattern += "(?:" + "|".join(_flex(n) for n in names) + ")" if names else r"\S.{0,58}?"
        else:
            pattern += _flex(part)
    hit = re.search(pattern, original, re.I | re.S) if pattern else None
    return re.sub(r"\s+", " ", hit.group(0)).strip() if hit else None
