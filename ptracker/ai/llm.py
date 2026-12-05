"""Talking to the model: one place for the API, the cache, the cost log and the spending limit.

Every call is a *structured* call: the model must answer by filling in a JSON schema (a forced tool
call), so the pipeline never has to parse free text. Each (task, model, prompt version, input) is sent
once; the answer is cached in the ai_call table, so re-running an update costs nothing for items
already read.

Without an ANTHROPIC_API_KEY the AI steps are skipped (`available()` is False) and the rest of the
pipeline runs as before.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m

ROOT = Path(__file__).resolve().parents[2]
API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"


def load_settings(path: Path | None = None) -> dict:
    with open(path or ROOT / "config" / "ai.toml", "rb") as fh:
        return tomllib.load(fh)


class OverBudget(Exception):
    """The run's spending limit was reached; remaining items wait for the next run."""


@dataclass
class Result:
    data: dict
    input_tokens: int = 0
    output_tokens: int = 0
    searches: int = 0
    citations: list[dict] = field(default_factory=list)   # [{url, title, cited_text}] from web search
    text: str = ""


class Backend(Protocol):
    def structured(self, model: str, system: str, prompt: str, tool: dict, max_tokens: int) -> Result: ...
    def research(self, model: str, system: str, prompt: str, allowed_domains: list[str], max_uses: int) -> Result: ...


class AnthropicBackend:
    def __init__(self, api_key: str, timeout: float = 120.0):
        self.client = httpx.Client(timeout=timeout, headers={
            "x-api-key": api_key, "anthropic-version": API_VERSION, "content-type": "application/json"})

    def _post(self, body: dict) -> dict:
        for attempt in range(4):
            r = self.client.post(API_URL, json=body)
            if r.status_code in (429, 500, 502, 503, 529):
                time.sleep(2 ** attempt * 5)
                continue
            r.raise_for_status()
            return r.json()
        r.raise_for_status()
        return r.json()

    def structured(self, model, system, prompt, tool, max_tokens):
        out = self._post({"model": model, "max_tokens": max_tokens, "system": system,
                          "messages": [{"role": "user", "content": prompt}],
                          "tools": [tool], "tool_choice": {"type": "tool", "name": tool["name"]}})
        block = next((b for b in out.get("content", []) if b.get("type") == "tool_use"), None)
        u = out.get("usage", {})
        return Result(block["input"] if block else {}, u.get("input_tokens", 0), u.get("output_tokens", 0))

    def research(self, model, system, prompt, allowed_domains, max_uses):
        """A web-search turn. Returns the answer text and the passages it cited (verbatim from the pages)."""
        out = self._post({"model": model, "max_tokens": 3000, "system": system,
                          "messages": [{"role": "user", "content": prompt}],
                          "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": max_uses,
                                     "allowed_domains": allowed_domains}]})
        text, cites = [], []
        for b in out.get("content", []):
            if b.get("type") == "text":
                text.append(b.get("text", ""))
                for c in b.get("citations") or []:
                    if c.get("type") == "web_search_result_location":
                        cites.append({"url": c.get("url"), "title": c.get("title"), "cited_text": c.get("cited_text", "")})
        u = out.get("usage", {})
        return Result({}, u.get("input_tokens", 0), u.get("output_tokens", 0),
                      (u.get("server_tool_use") or {}).get("web_search_requests", 0), cites, "\n".join(text))


class FakeBackend:
    """For tests and the offline demo: answers come from a JSON file of canned responses.

    Keys are "<task>:<key>" where key is what the caller passes (a source URL, a promise id...). A missing
    key returns an empty answer, which every task treats as "nothing found".
    """
    def __init__(self, responses: dict):
        self.responses = responses
        self.current_key = ""
        self.labels: dict[str, str] = {}   # party id -> label used in this call, so canned answers can say {alp}

    def _fill(self, obj):
        if isinstance(obj, str):
            for pid, lab in self.labels.items():
                obj = obj.replace("{" + pid + "}", lab)
            return obj
        if isinstance(obj, list):
            return [self._fill(x) for x in obj]
        if isinstance(obj, dict):
            return {k: self._fill(v) for k, v in obj.items()}
        return obj

    def structured(self, model, system, prompt, tool, max_tokens):
        return Result(self._fill(self.responses.get(f"{tool['name']}:{self.current_key}", {})), 1000, 200)

    def research(self, model, system, prompt, allowed_domains, max_uses):
        r = self.responses.get(f"research:{self.current_key}", {})
        return Result({}, 3000, 500, 1 if r else 0, r.get("citations", []), r.get("text", ""))


class AI:
    """What the rest of the pipeline uses. Tracks spending for this run and caches every answer."""

    def __init__(self, session: Session, backend: Backend | None, settings: dict | None = None):
        self.s = session
        self.backend = backend
        self.cfg = settings or load_settings()
        self.spent = 0.0
        self.calls = 0
        self.cached = 0
        self.searches = 0

    @classmethod
    def from_env(cls, session: Session, settings: dict | None = None) -> "AI":
        cfg = settings or load_settings()
        fake = os.environ.get("PT_AI_FAKE")
        if fake:
            return cls(session, FakeBackend(json.loads(Path(fake).read_text())), cfg)
        key = os.environ.get("ANTHROPIC_API_KEY")
        return cls(session, AnthropicBackend(key) if key and cfg.get("enabled", True) else None, cfg)

    def available(self) -> bool:
        return self.backend is not None

    # -------------------------------------------------------------- cost
    def _price(self, model: str, res: Result) -> float:
        p = self.cfg.get("prices", {}).get(model, {"input": 1.0, "output": 5.0})   # unknown model: assume dearer
        return (res.input_tokens * p["input"] + res.output_tokens * p["output"]) / 1e6 + \
            res.searches * self.cfg.get("prices", {}).get("web_search_per_1000", 10.0) / 1000

    def _check_budget(self):
        if self.spent >= float(self.cfg.get("max_usd_per_run", 3.0)):
            raise OverBudget(f"spent ${self.spent:.2f} this run")

    def _cache_key(self, task, model, payload) -> str:
        raw = json.dumps([task, model, self.cfg.get("prompt_version", "1"), payload], sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()

    def _cached(self, key):
        row = self.s.scalar(select(m.AiCall).where(m.AiCall.key == key))
        if row is not None:
            self.cached += 1
        return row

    def _log(self, key, task, model, out, res):
        cost = self._price(model, res)
        self.spent += cost
        self.calls += 1
        self.searches += res.searches
        self.s.add(m.AiCall(key=key, task=task, model=model, output=out, input_tokens=res.input_tokens,
                            output_tokens=res.output_tokens, searches=res.searches, cost_usd=round(cost, 6)))
        self.s.flush()

    # -------------------------------------------------------------- calls
    def structured(self, task: str, tool: dict, system: str, prompt: str, *, key: str = "",
                   model: str | None = None, max_tokens: int = 2000, labels: dict | None = None) -> dict:
        model = model or self.cfg["model"]
        ck = self._cache_key(task, model, [system, prompt])
        row = self._cached(ck)
        if row is not None:
            return row.output
        self._check_budget()
        if isinstance(self.backend, FakeBackend):
            self.backend.current_key, self.backend.labels = key, labels or {}
        res = self.backend.structured(model, system, prompt, tool, max_tokens)
        self._log(ck, task, model, res.data, res)
        return res.data

    def research(self, task: str, system: str, prompt: str, *, key: str = "", max_uses: int = 3) -> Result:
        model = self.cfg.get("research_model", self.cfg["model"])
        ck = self._cache_key(task, model, [system, prompt])
        row = self._cached(ck)
        if row is not None:
            o = row.output
            return Result({}, citations=o.get("citations", []), text=o.get("text", ""))
        self._check_budget()
        if isinstance(self.backend, FakeBackend):
            self.backend.current_key = key
        res = self.backend.research(model, system, prompt, self.cfg.get("comparisons", {}).get("allowed_domains", []),
                                    max_uses)
        self._log(ck, task, model, {"text": res.text, "citations": res.citations}, res)
        return res

    def summary(self) -> str:
        return (f"AI: {self.calls} calls (${self.spent:.2f}), {self.cached} answers reused from cache"
                + (f", {self.searches} web searches" if self.searches else ""))


def tool(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": properties, "required": required or list(properties)}}


Json = dict[str, Any]
