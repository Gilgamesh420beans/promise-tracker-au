"""The questions the AI is asked, and the exact shape its answers must take.

All prompts share one set of ground rules (SYSTEM): judge only what is in the text, quote it, treat every
party the same way, and never supply facts from memory. The code then checks the quotes and applies
the grading rules itself, so the model describes and the rules decide.
"""
from __future__ import annotations

from .llm import tool

SYSTEM = """You help a non-partisan Australian website that tracks political promises. You read sources and \
report what they say, in a fixed format.

Ground rules:
- Use only the text you are given. Never add facts, figures or context from your own knowledge.
- Every finding needs a quote copied exactly from the text (up to 40 words). If you can't quote it, leave it out.
- Party and politician names have been replaced with labels such as "Party A" and "Politician 2 (Party B)". \
Don't guess who they are; judge every label by the same standard.
- Describe; don't take sides. A claim is not true because a source says it, and not false because you disagree.
- Prefer leaving something out to guessing."""

RELATIONS = ["progress", "delivered_claim", "setback", "cancellation", "government_claim", "mention", "not_about"]
EVIDENCE_CITED = ["evaluation_or_study", "official_statistics", "expert_opinion", "anecdote", "none"]
FRAMING = {
    "cost_without_benefit": "Reports what something costs (or its downsides) without its stated benefits, "
                            "benefit-cost ratio or what it replaces.",
    "benefit_without_cost": "Reports benefits or sale proceeds without the costs, risks, or income given up "
                            "(e.g. selling an asset without the dividends or control lost).",
    "timing_as_cause": "Says a policy caused an outcome only because one came after the other.",
    "ignores_wider_trend": "Credits or blames a government for a change without saying whether the same change "
                           "happened elsewhere or before the policy.",
    "loaded_language": "Uses emotive or loaded words in place of facts to describe a policy or party.",
    "unnamed_sources": "Rests a key claim on unnamed sources.",
    "one_side_only": "Quotes or presents only one side of a contested question.",
}


def read_article_tool(indicators: list[str], issues: list[str], campaign: bool) -> dict:
    props = {
        "about_promises": {"type": "array", "description": "One entry per listed promise this source is about.",
                           "items": {"type": "object", "properties": {
                               "promise_id": {"type": "string"},
                               "relation": {"type": "string", "enum": RELATIONS,
                                            "description": "progress = reports concrete steps or results; "
                                            "delivered_claim = says it has been delivered; setback = delays, "
                                            "shortfalls, problems; cancellation = says it is scrapped or won't "
                                            "proceed; government_claim = the government's own claim of success "
                                            "with no independent check; mention = mentioned only; not_about = "
                                            "the source is not really about this promise."},
                               "summary": {"type": "string", "description": "Under 25 words, your own words."},
                               "figures": {"type": "array", "items": {"type": "object", "properties": {
                                   "label": {"type": "string"}, "value": {"type": "number"},
                                   "unit": {"type": "string"},
                                   "kind": {"type": "string", "enum": ["progress", "cost", "benefit", "target"]}},
                                   "required": ["label", "value", "unit", "kind"]}},
                               "quote": {"type": "string"}},
                               "required": ["promise_id", "relation", "summary", "figures", "quote"]}},
        "tone": {"type": "array", "description": "For each party label the source discusses: is the party's "
                 "conduct presented favourably, neutrally or unfavourably? Judge the presentation, not the facts.",
                 "items": {"type": "object", "properties": {
                     "party": {"type": "string"},
                     "tone": {"type": "string", "enum": ["favourable", "neutral", "unfavourable"]},
                     "basis": {"type": "string", "description": "Under 20 words: what in the text sets the tone."}},
                     "required": ["party", "tone", "basis"]}},
        "claims": {"type": "array", "description": "Claims that a policy or a party CAUSED an outcome, or that a "
                   "policy worked / didn't work. Not ordinary facts.",
                   "items": {"type": "object", "properties": {
                       "text": {"type": "string", "description": "The claim in neutral words, under 30 words."},
                       "party": {"type": ["string", "null"], "description": "Party label credited or blamed."},
                       "promise_id": {"type": ["string", "null"]},
                       "type": {"type": "string", "enum": ["causal", "outcome"]},
                       "direction": {"type": "string", "enum": ["credit", "blame", "neutral"]},
                       "evidence_cited": {"type": "string", "enum": EVIDENCE_CITED,
                                          "description": "What the source itself offers in support. "
                                          "evaluation_or_study = a named evaluation, audit, modelling or study "
                                          "that tested the cause; official_statistics = figures from an official "
                                          "agency; expert_opinion = someone's view; anecdote = examples or "
                                          "stories; none = nothing."},
                       "evidence_ref": {"type": ["string", "null"], "description": "Name of the study or data, if given."},
                       "indicator": {"type": ["string", "null"], "enum": indicators + [None],
                                     "description": "The measure the claim is about, if it is one of these."},
                       "quote": {"type": "string"}},
                       "required": ["text", "party", "promise_id", "type", "direction", "evidence_cited",
                                    "evidence_ref", "indicator", "quote"]}},
        "framing": {"type": "array", "description": "Ways the source presents information that could mislead. "
                    "Apply the same test to every party and every kind of policy: "
                    + " ".join(f"{k}: {v}" for k, v in FRAMING.items()),
                    "items": {"type": "object", "properties": {
                        "type": {"type": "string", "enum": list(FRAMING)},
                        "quote": {"type": "string"},
                        "note": {"type": "string", "description": "Under 25 words: what is missing or loaded."}},
                        "required": ["type", "quote", "note"]}},
        "issues": {"type": "array", "items": {"type": "string", "enum": issues},
                   "description": "Which of these issues the source is about (0-3)."},
        "new_issue": {"type": ["string", "null"], "description": "If the source is mainly about a public issue "
                      "not in the list, name it in 1-4 words; else null."},
    }
    if campaign:
        props["campaign_promises"] = {
            "type": "array", "description": "New commitments a party makes in this source: something a party "
            "says it WILL do if elected or in government. Not criticism, not past achievements, not vague hopes.",
            "items": {"type": "object", "properties": {
                "party": {"type": "string"},
                "title": {"type": "string", "description": "The commitment in under 20 neutral words."},
                "specific": {"type": "boolean", "description": "True only if it names a concrete action, amount, "
                             "target or program (not 'make housing affordable')."},
                "cost_aud": {"type": ["number", "null"]}, "deadline": {"type": ["string", "null"]},
                "target": {"type": ["string", "null"]}, "portfolio": {"type": ["string", "null"]},
                "issues": {"type": "array", "items": {"type": "string", "enum": issues}},
                "quote": {"type": "string"}},
                "required": ["party", "title", "specific", "cost_aud", "deadline", "target", "portfolio", "issues",
                             "quote"]}}
    return tool("record_reading", "Record what the source says.", props)


def read_article_prompt(*, kind: str, jurisdiction: str | None, promises: list[tuple[str, str]], text: str,
                        read_from: str, campaign: bool) -> str:
    plist = "\n".join(f"- {pid}: {title}" for pid, title in promises) or "- (none)"
    extra = ("\nAn election campaign is under way in this jurisdiction: also list any new commitments parties make."
             if campaign else "")
    return (f"Source type: {kind}. Jurisdiction: {jurisdiction or 'not stated'}. "
            f"{'Only a short summary of the source is available.' if read_from == 'summary' else ''}\n\n"
            f"Promises this source might be about:\n{plist}\n{extra}\n\n<source>\n{text}\n</source>")


def tag_promise_tool(issues: list[str]) -> dict:
    return tool("record_tags", "Record issue tags and search phrases for a promise.", {
        "issues": {"type": "array", "items": {"type": "string", "enum": issues},
                   "description": "1-3 issues. Include an issue the promise is meant to help with even if it sits "
                   "in another portfolio (e.g. training builders also serves housing supply)."},
        "keywords": {"type": "array", "items": {"type": "string"},
                     "description": "3-8 short phrases news and official documents would use for THIS promise: "
                     "program names, nicknames, bill names. Specific enough not to match unrelated stories."},
        "specific": {"type": "boolean", "description": "False if it is a broad aspiration with no concrete action."}})


def tag_promise_prompt(title: str, portfolio: str | None, jurisdiction: str) -> str:
    return f"Promise ({jurisdiction}): {title}\nPortfolio: {portfolio or 'not stated'}"


CHECK_EVIDENCE = ["causal_test", "data_without_comparison", "opinion", "none", "claim_not_in_text"]


def check_claim_tool() -> dict:
    return tool("record_check", "Record your check of the claim.", {
        "evidence": {"type": "string", "enum": CHECK_EVIDENCE,
                     "description": "causal_test = the source cites a study, evaluation, audit or modelling that "
                     "compared what happened with what would have happened otherwise (a control group, other "
                     "places, or a counterfactual); data_without_comparison = figures show the change but nothing "
                     "rules out other causes; opinion = a person's view; none = nothing offered; "
                     "claim_not_in_text = the source doesn't actually make this claim."},
        "other_causes_mentioned": {"type": "boolean",
                                   "description": "Does the source itself mention other possible causes?"},
        "note": {"type": "string", "description": "Under 30 words, plain English, for readers."}})


def check_claim_prompt(claim: str, quote: str, context: str) -> str:
    return ("Another reader extracted this claim from the source. Check it independently.\n\n"
            f"Claim: {claim}\nQuoted passage: \"{quote}\"\n\n<source>\n{context}\n</source>\n\n"
            "Question: what evidence does the source give that the policy or party CAUSED this outcome, as opposed "
            "to it simply happening at the same time? Be equally strict whichever party is credited or blamed.")


def comparison_research_prompt(title: str, jurisdiction: str, detail: str) -> str:
    return (f"An Australian promise ({jurisdiction}): {title}. {detail}\n\n"
            "Find up to 3 policies with a similar design that were tried in other countries or other Australian "
            "states or territories AND have been evaluated (by a government evaluation, audit office, OECD/IMF/World "
            "Bank, or peer-reviewed research). For each, say where, when, what the policy did, and what the "
            "evaluation found about whether it achieved its aim, citing the evaluation. Include results that "
            "worked and results that didn't. If you find no evaluation, say so; don't rely on news reports or "
            "on what you remember.")


def comparison_extract_tool() -> dict:
    return tool("record_comparisons", "Record evaluated comparisons found in the research notes.", {
        "comparisons": {"type": "array", "items": {"type": "object", "properties": {
            "place": {"type": "string"}, "scope": {"type": "string", "enum": ["international", "state"]},
            "policy_name": {"type": "string"}, "years": {"type": "string"},
            "still_running": {"type": "boolean"},
            "similarity": {"type": "string", "enum": ["High", "Medium", "Low"]},
            "similarity_notes": {"type": "string", "description": "Under 30 words: how the design matches."},
            "what_happened": {"type": "string", "description": "Under 40 words: what the evaluation found."},
            "verdict": {"type": "string", "enum": ["Worked", "Mixed", "Didn't work", "Unclear"]},
            "key_difference": {"type": "string", "description": "Under 30 words: what differs from Australia now."},
            "url": {"type": "string", "description": "Must be one of the cited URLs."},
            "cited_text": {"type": "string", "description": "The cited passage the finding rests on, copied exactly."}},
            "required": ["place", "scope", "policy_name", "years", "still_running", "similarity", "similarity_notes",
                         "what_happened", "verdict", "key_difference", "url", "cited_text"]}}})


def comparison_extract_prompt(title: str, notes: str, citations: list[dict]) -> str:
    cites = "\n".join(f"[{i + 1}] {c['url']} :: \"{c['cited_text']}\"" for i, c in enumerate(citations))
    return (f"Promise: {title}\n\nResearch notes:\n{notes}\n\nCited passages:\n{cites}\n\n"
            "Record only comparisons whose finding is supported by one of the cited passages.")


def check_comparison_tool() -> dict:
    return tool("record_comparison_check", "Record your check of one comparison.", {
        "passage_supports_finding": {"type": "boolean"},
        "verdict_fair": {"type": "boolean", "description": "Is the Worked/Mixed/Didn't work label a fair reading of "
                         "the passage, not stronger than it?"},
        "design_similar": {"type": "boolean", "description": "Is the policy genuinely similar in design?"},
        "note": {"type": "string", "description": "Under 30 words."}})


def check_comparison_prompt(title: str, c: dict) -> str:
    return (f"Australian promise: {title}\n\nComparison: {c['place']} - {c['policy_name']} ({c['years']}).\n"
            f"Claimed finding: {c['what_happened']} Verdict: {c['verdict']}.\n\n"
            f"Passage from the evaluation ({c['url']}):\n\"{c['cited_text']}\"\n\n"
            "Check the comparison against the passage alone.")
