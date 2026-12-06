"""Command line: python -m ptracker.cli <command>

  init            create tables and load seed data
  ingest NAME     run one adapter (or 'all') from config/sources.toml
  ingest-demo     run every adapter offline against tests/fixtures (no network)
  rescore         recompute every reliability score (after a methodology change)
  review          list pending status proposals and unconfirmed matches
  approve ID EDITOR [NOTE] / reject ID EDITOR NOTE
  export PATH     write the static JSON snapshot the website is built from
  auto            apply the automatic review rules (stands in for editors)
  update [--offline]  the whole unattended run: ingest all -> AI reading (if a key is set) -> auto review ->
                  rescore -> export. --offline uses fixtures and canned AI answers
  due DAYS        print true if today is an update day (DAYS like "1,15", or any day of an election campaign)
  ai-cost         what the AI has cost so far, by task and month
  schedule        run the ingestion scheduler (refresh intervals from config)
  probe NAME      fetch live once and print the first records, to check field names
  guard           exit 1 if any synthetic [FIXTURE] data is in this database (run against staging/prod)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import logging
import sys
from pathlib import Path

from sqlalchemy import select

from . import models as m
from . import history
from . import queries as q
from . import review
from .db import init_db, session_scope
from .ingest.adapters import REGISTRY
from .pipeline import ROOT, load_config, rescore_all, run_adapter
from .seed import seed

FIXTURES = ROOT / "tests" / "fixtures"


def _json(o):
    if isinstance(o, (dt.date, dt.datetime)):
        return o.isoformat()
    raise TypeError(type(o))


def export(path: Path, today: dt.date) -> None:
    with session_scope() as s:
        snap = {"generated": today.isoformat(),
                "jurisdictions": [q.jurisdiction_summary(s, j.code, today) for j in s.scalars(select(m.Jurisdiction))],
                "promises": {}, "boards": {}, "timelines": {}}
        from .scoring import BANDS, METHOD_VERSION, TYPE_SCORES, WEIGHTS
        from .auto_review import RULES_VERSION
        snap["methodology"] = {"version": METHOD_VERSION, "rules_version": RULES_VERSION,
                               "formula": "R = 0.30T + 0.20I + 0.15H + 0.15C + 0.10X + 0.10F",
                               "weights": WEIGHTS, "type_scores": {k.value: v for k, v in TYPE_SCORES.items()},
                               "bands": [{"min": lo, "label": name} for lo, name in BANDS]}
        for p in s.scalars(select(m.Promise)):
            d = q.promise_dict(p, today, full=True)
            d["changes"] = q.changes_for_promise(s, p)
            d["metrics"] = [{"id": ser.id, "name": ser.name, "unit": ser.unit, "publisher": ser.publisher,
                             "government_reported": ser.independence == m.Independence.MINISTER,
                             "points": [{"date": pt.date, "value": pt.value, "label": pt.label} for pt in ser.points]}
                            for ser in (s.get(m.MetricSeries, i) for i in p.metric_series_ids) if ser]
            d.update(q.claims_for(s, p.id))
            d["similar_elsewhere"] = q.similar_elsewhere(s, p)
            snap["promises"][p.id] = d
        from .ai.llm import load_settings
        ai_cfg = load_settings()
        snap["issues"] = q.issues_list(s)
        snap["coverage"] = q.coverage(s, int(ai_cfg.get("min_articles_for_coverage", 20)))
        snap["claims"] = q.recent_claims(s)
        calls = list(s.scalars(select(m.AiCall)))
        snap["ai"] = {"enabled": bool(calls), "model": ai_cfg.get("model"), "prompt_version": ai_cfg.get("prompt_version"),
                      "sources_read": len(list(s.scalars(select(m.SourceReading.id)))),
                      "claims": len(list(s.scalars(select(m.Claim.id)))),
                      "spent_usd_total": round(sum(c.cost_usd for c in calls), 2)}
        for j in snap["jurisdictions"]:
            snap["boards"][j["code"]] = q.board(s, j["code"], today)
            snap.setdefault("donations", {})[j["code"]] = q.donations_summary(s, j["code"])
            j.pop("verify_note", None)
            snap.setdefault("governments", {})[j["code"]] = history.governments(s, j["code"], today)
            snap.setdefault("upcoming", {})[j["code"]] = q.upcoming(s, j["code"], today)
            snap.setdefault("changes", {})[j["code"]] = q.changes(s, j["code"])
            snap["timelines"][j["code"]] = {z: q.timeline(s, j["code"], today, z)
                                            for z in ("month", "quarter", "fy", "year", "term", "decade")}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snap, default=_json, indent=1))
    print(f"wrote {path} ({path.stat().st_size // 1024} KB)")


def main(argv: list[str]) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    cmd, args = (argv[0], argv[1:]) if argv else ("help", [])
    if cmd == "init":
        init_db()
        with session_scope() as s:
            seed(s)
            s.flush()
            print("seeded; rescored", rescore_all(s), "evidence links")
    elif cmd in ("ingest", "ingest-demo"):
        offline = cmd == "ingest-demo"
        cfg = load_config(ROOT / "config" / ("demo.toml" if offline else "sources.toml"))
        names = list(REGISTRY) if not args or args[0] == "all" else args
        with session_scope() as s:
            for n in names:
                if n not in cfg:
                    continue
                rep = run_adapter(s, n, cfg[n], offline=offline, fixture_dir=FIXTURES if offline else None)
                print(f"{n:22} sources+{rep.new_sources:<3} instruments {rep.instruments:<3} metrics+{rep.metrics:<3} "
                      f"donations+{rep.donations:<3} matches {rep.candidate_matches:<3} proposals {rep.proposals}"
                      + (f"  errors: {rep.errors}" if rep.errors else ""))
    elif cmd == "auto":
        from .auto_review import run as auto_run
        with session_scope() as s:
            rep = auto_run(s, dt.date.today())
            print(f"matches confirmed {rep.matches_confirmed}, held {rep.matches_held}; "
                  f"status changes applied {rep.proposals_applied}, held {rep.proposals_held}")
            for line in rep.log:
                print("  ", line)
    elif cmd == "update":
        from .auto_review import run as auto_run
        offline = "--offline" in args
        if offline:   # the offline demo also runs the AI steps, with canned answers and a synthetic campaign
            os.environ.setdefault("PT_AI_FAKE", str(FIXTURES / "ai_responses.json"))
            os.environ.setdefault("PT_ELECTIONS_FILE", str(FIXTURES / "elections_demo.toml"))
        init_db()
        with session_scope() as s:
            seed(s)
            n_hist = history.sync(s)
            if n_hist:
                print(f"history: {n_hist} past governments added")
        cfg = load_config(ROOT / "config" / ("demo.toml" if offline else "sources.toml"))
        failures = attempted = 0
        with session_scope() as s:
            for n in REGISTRY:
                c = cfg.get(n)
                if not c or (not offline and not c.get("enabled", True)):
                    continue
                attempted += 1
                try:
                    rep = run_adapter(s, n, c, offline=offline, fixture_dir=FIXTURES if offline else None)
                    print(f"{n:20} +{rep.new_sources} sources, +{rep.promises_added} promises, {rep.candidate_matches} matches"
                          + (f"  errors: {rep.errors}" if rep.errors else ""))
                    failures += bool(rep.errors)
                except Exception as e:   # one broken site must not stop the run
                    failures += 1
                    print(f"{n:20} FAILED: {e}")
            from .ai.run import run as ai_run
            from .ingest.base import Fetcher
            arep = ai_run(s, dt.date.today(), fetcher=None if offline else Fetcher("ai_reader", offline=False))
            print(f"AI reading: {arep.read} sources read, {arep.links} links, {arep.claims} claims graded, "
                  f"{arep.published} campaign promises published, {arep.comparisons} comparisons"
                  + (f", {arep.dropped_quotes} findings dropped (quote not in source)" if arep.dropped_quotes else "")
                  + (f" [{arep.stopped}]" if arep.stopped else ""))
            rep = auto_run(s, dt.date.today())
            print(f"auto review: {rep.matches_confirmed} links confirmed, {rep.proposals_applied} status changes")
            rescore_all(s)
        out = Path(args[args.index("--out") + 1]) if "--out" in args else ROOT / "web" / "data" / "snapshot.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        export(out, dt.date.today())
        print(f"adapters with errors: {failures} of {attempted}")
        if attempted and failures == attempted:
            # Every source failed: something is wrong (network, site changes). Fail the run so GitHub emails
            # the owner, and don't deploy. Partial failures still publish what did work.
            sys.exit(2)
    elif cmd == "due":
        # Update days: the regular days of the month, plus every day of an election campaign
        from .ai.run import active_campaigns
        today = dt.date.today()
        regular = {int(x) for x in (args[0] if args else "1,15").split(",") if x.strip()}
        print("true" if today.day in regular or active_campaigns(today) else "false")
    elif cmd == "ai-cost":
        with session_scope() as s:
            rows: dict = {}
            for c in s.scalars(select(m.AiCall)):
                k = (c.created_at.strftime("%Y-%m"), c.task)
                n, usd = rows.get(k, (0, 0.0))
                rows[k] = (n + 1, usd + c.cost_usd)
            for (month, task), (n, usd) in sorted(rows.items()):
                print(f"{month}  {task:22} {n:6} calls  US${usd:8.2f}")
            print(f"total US${sum(v[1] for v in rows.values()):.2f}")
    elif cmd == "rescore":
        with session_scope() as s:
            print("rescored", rescore_all(s))
    elif cmd == "review":
        with session_scope() as s:
            for p in review.pending(s):
                print(f"[proposal {p.id}] {p.promise_id}: {p.current_status.value} -> {p.proposed_status.value} | {p.reason}")
            for e in review.pending_matches(s):
                print(f"[match {e.id}] {e.promise_id} <- {e.source.title[:70]!r} ({e.stance}, {e.match_score})")
    elif cmd == "approve":
        with session_scope() as s:
            ch = review.approve(s, int(args[0]), args[1], " ".join(args[2:]) or None)
            print("approved ->", ch.status.value)
    elif cmd == "reject":
        with session_scope() as s:
            review.reject(s, int(args[0]), args[1], " ".join(args[2:]))
            print("rejected")
    elif cmd == "export":
        export(Path(args[0] if args else "web/data/snapshot.json"), dt.date.today())
    elif cmd == "schedule":
        from .scheduler import run_forever
        run_forever()
    elif cmd == "guard":
        with session_scope() as s:
            bad = [x.title for x in s.scalars(select(m.Source).where(m.Source.title.contains("[FIXTURE]")))]
            bad += [x.title for x in s.scalars(select(m.Promise).where(m.Promise.title.contains("[FIXTURE]")))]
            bad += [x.donor_name for x in s.scalars(select(m.Donation).where(m.Donation.donor_name.contains("[FIXTURE]")))]
            if bad:
                print(f"FAIL: {len(bad)} fixture records in this database, e.g. {bad[0]!r}")
                sys.exit(1)
            print("ok: no fixture data")
    elif cmd == "probe":
        from .ingest.base import Fetcher
        cfg = load_config().get(args[0], {})
        batch = REGISTRY[args[0]](cfg, Fetcher(args[0], offline=False)).run()
        for rec in (batch.sources + batch.instruments + batch.metrics + batch.donations)[:5]:
            print(rec)
        print("errors:", batch.errors)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
