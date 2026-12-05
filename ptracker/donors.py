"""Classify donors by kind (individual / organisation) and sector, from the name alone.

Rules live in config/donor_sectors.toml so they can be improved without code changes.
Explicit overrides win over keywords. Anything unmatched stays "Unclassified" rather than
being guessed. The site labels sectors as "classified automatically from the donor's name".

Privacy: individuals are never named on the site; they are counted and summed.
"""
from __future__ import annotations

import re
import tomllib
from functools import lru_cache
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config" / "donor_sectors.toml"

ORG_MARKERS = re.compile(
    r"\b(pty|ltd|limited|inc|incorporated|corp|corporation|company|co\.|group|holdings|trust|foundation|union|"
    r"association|assoc|council|club|society|federation|institute|partners|partnership|services|australia|"
    r"international|enterprises|investments|capital|fund|bank|party|branch|division|committee|campaign|"
    r"organisation|organization|network|alliance|chamber|church|university|college|commission|electoral|government|department|office|agency|treasury|the)\b", re.I)

STATES = [("NSW", r"\b(nsw|new south wales)\b"), ("VIC", r"\b(vic|victoria[n]?)\b"), ("QLD", r"\b(qld|queensland)\b"),
          ("WA", r"\b(w\.?a\.?|western australia)\b"), ("SA", r"\b(s\.?a\.?|south australia[n]?)\b"),
          ("TAS", r"\b(tas|tasmania[n]?)\b"), ("ACT", r"\b(act|australian capital territory)\b"),
          ("NT", r"\b(n\.?t\.?|northern territory)\b")]


@lru_cache(maxsize=1)
def rules() -> dict:
    with open(CONFIG, "rb") as fh:
        return tomllib.load(fh)


def donor_kind(name: str) -> str:
    n = name.strip()
    if ORG_MARKERS.search(n) or any(ch.isdigit() for ch in n) or len(n.split()) > 5:
        return "organisation"
    return "individual" if 2 <= len(n.split()) <= 4 else "organisation"


def sector(name: str, receipt_type: str = "Donation") -> str:
    if receipt_type == "Public funding":
        return "Public funding"
    low = name.lower()
    for exact, sec in rules().get("overrides", {}).items():
        if exact.lower() in low:
            return sec
    if donor_kind(name) == "individual":
        return "Individuals"
    for sec, words in rules().get("sectors", {}).items():
        if any(re.search(rf"\b{re.escape(w.lower())}", low) for w in words):
            return sec
    return "Unclassified"


def branch_state(recipient: str) -> str | None:
    """'Liberal Party of Australia - NSW Division' -> 'NSW'. National/federal bodies -> None."""
    low = recipient.lower()
    if re.search(r"\(national\)|national (secretariat|executive|office)|federal (secretariat|executive|office)", low):
        return None
    for code, pat in STATES:
        if re.search(pat, low):
            return code
    return None
