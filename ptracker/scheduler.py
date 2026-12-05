"""Scheduled ingestion. Each adapter's `cron` in config/sources.toml sets its refresh.

In production prefer one container running `python -m ptracker.cli schedule`,
or call `python -m ptracker.cli ingest <name>` from your platform's cron.
"""
from __future__ import annotations

import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from .db import session_scope
from .pipeline import load_config, run_adapter

log = logging.getLogger("ptracker.scheduler")


def job(name: str, cfg: dict) -> None:
    try:
        with session_scope() as s:
            rep = run_adapter(s, name, cfg)
            log.info("%s done: %s", name, rep)
    except Exception:  # keep the scheduler alive; errors go to logs/alerting
        log.exception("adapter %s failed", name)


def run_forever() -> None:
    cfg = load_config()
    sched = BlockingScheduler(timezone="Australia/Sydney")
    for name, c in cfg.items():
        if isinstance(c, dict) and c.get("cron") and c.get("enabled", True):
            sched.add_job(job, CronTrigger.from_crontab(c["cron"]), args=[name, c], id=name,
                          max_instances=1, coalesce=True)
            log.info("scheduled %s at %s", name, c["cron"])
    sched.start()
