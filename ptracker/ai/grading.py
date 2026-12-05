"""How claims are graded. Plain rules, applied by code, the same for every party.

A claim that a policy or party caused something is graded on the evidence behind it:

  A  Backed by an evaluation: a study, audit, evaluation or modelling that compared what happened with what
     would have happened otherwise. Both the reader and the independent checker must see this.
  B  Backed by official data: official figures show the change, but nothing rules out other causes.
  C  Timing or opinion only: someone's view, examples, or "it happened after the policy". Also B claims
     where comparable places saw the same change over the same period (see context.py).
  D  No evidence given.

The final grade is the LOWER of the reader's and the checker's view. Only A and B claims count toward
"Did it work?"; C and D claims are shown with a plain label saying they aren't backed by evidence.
"""
from __future__ import annotations

READER = {"evaluation_or_study": "A", "official_statistics": "B", "expert_opinion": "C", "anecdote": "C", "none": "D"}
CHECKER = {"causal_test": "A", "data_without_comparison": "B", "opinion": "C", "none": "D"}
LABELS = {"A": "Backed by an evaluation", "B": "Backed by official data", "C": "Timing or opinion only",
          "D": "No evidence given"}


def grade(reader_evidence: str, checker_evidence: str | None, context: dict | None) -> tuple[str | None, str | None]:
    """Return (grade, note). grade None means drop the claim (the checker found it isn't in the source)."""
    if checker_evidence == "claim_not_in_text":
        return None, None
    r = READER.get(reader_evidence, "D")
    c = CHECKER.get(checker_evidence or "", r)
    g = max(r, c)   # letters: later = weaker
    note = None
    if context and context.get("verdict") == "wider_trend" and g in ("A", "B"):
        if g == "B":
            g = "C"
        note = context["note"]
    elif context:
        note = context["note"]
    return g, note


def counts_as_evidence(g: str) -> bool:
    return g in ("A", "B")
