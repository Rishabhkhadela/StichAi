"""Bounded admission and private operational counters. No identities in metric labels."""

import json
import logging
import time
from collections import OrderedDict
from threading import Lock

from redis import Redis
from sqlalchemy import func, select

from . import db as d


class Window:
    """Per-process bound before JWT work. Never trust forwarded IP headers."""

    def __init__(self, capacity=4096):
        self.rows = OrderedDict()
        self.capacity = capacity
        self.lock = Lock()

    def allow(self, key, limit):
        with self.lock:
            now = time.monotonic()
            start, n = self.rows.pop(key, (now, 0))
            if now - start >= 60:
                start, n = now, 0
            if len(self.rows) >= self.capacity:
                self.rows.popitem(last=False)
            self.rows[key] = (start, n + 1)
            return n < limit


def bucket(s):
    return f"ops:{s.queue}:{int(time.time() // 3600)}"


def record(client, s, status, duration, error):
    try:
        key = bucket(s)
        pipe = client.pipeline(transaction=False)
        pipe.hincrby(key, "requests", 1)
        pipe.hincrby(key, "request_us", int(duration * 1e6))
        if status >= 400:
            pipe.hincrby(key, "errors", 1)
        if error == "STORAGE_UNAVAILABLE":
            pipe.hincrby(key, "storage_errors", 1)
        pipe.expire(key, 7200)
        pipe.execute()
    except Exception:
        # Loss of telemetry must not roll back a successful API transaction.
        logging.getLogger("stitchai").warning('{"error":"METRICS_UNAVAILABLE"}')


def summary(s):
    client = Redis.from_url(
        s.redis_url.get_secret_value(),
        socket_timeout=2,
        socket_connect_timeout=2,
        decode_responses=True,
    )
    http = {k: int(v) for k, v in client.hgetall(bucket(s)).items()}
    http["mean_ms"] = http.get("request_us", 0) / max(1, http.get("requests", 0)) / 1000
    factory = d.sessions(s)
    try:
        with factory() as db:
            j = d.DigitizingJob
            counts = dict(
                db.execute(select(j.state, func.count()).group_by(j.state)).all()
            )
            terminal = sum(
                counts.get(k, 0) for k in ("SUCCEEDED", "CANCELLED", "FAILED")
            )
            total = sum(counts.values())
            a = d.JobAttempt
            retry = db.scalar(select(func.count()).select_from(j).where(j.number > 1))
            seconds = db.scalar(
                select(func.avg(func.extract("epoch", a.ended - a.created))).where(
                    a.ended.is_not(None)
                )
            )
            waited = db.execute(
                select(func.avg(a.queued_ms), func.max(a.queued_ms))
            ).one()
            queued = select(d.JobEvent.job_id, func.max(d.JobEvent.created).label("at"))
            queued = queued.where(d.JobEvent.state == "QUEUED")
            since = queued.group_by(d.JobEvent.job_id).subquery()
            oldest = db.scalar(
                select(func.min(since.c.at))
                .join(j, j.id == since.c.job_id)
                .where(j.state == "QUEUED")
            )
            running = j.state.in_(("RUNNING", "CANCEL_REQUESTED"))
            large = db.scalar(select(func.count()).where(j.large, running))
            reason = d.ValidationSummary.report["reason"].as_string()
            reasons = {}
            for msg, n in db.execute(
                select(reason, func.count())
                .where(d.ValidationSummary.report["machine"].as_string() == "REJECTED")
                .group_by(reason)
            ):
                code = next(
                    (
                        k
                        for k in ("quantiz", "trim", "hoop", "length", "unsupported")
                        if k in (msg or "").lower()
                    ),
                    "other",
                )
                reasons[code] = reasons.get(code, 0) + n
            return dict(
                http_current_utc_hour=http,
                broker_depth=client.llen(s.queue),
                durable_jobs=counts,
                active=counts.get("RUNNING", 0) + counts.get("CANCEL_REQUESTED", 0),
                success_fraction=counts.get("SUCCEEDED", 0) / terminal
                if terminal
                else None,
                failure_fraction=counts.get("FAILED", 0) / terminal
                if terminal
                else None,
                retry_fraction=retry / total if total else None,
                active_large=large,
                # Waiting and running are two figures. The time limit is about running.
                mean_queued_s=float(waited[0]) / 1000
                if waited[1] is not None
                else None,
                longest_queued_s=waited[1] / 1000 if waited[1] is not None else None,
                oldest_waiting_s=(d.now() - oldest).total_seconds() if oldest else None,
                mean_ended_attempt_s=float(seconds) if seconds is not None else None,
                export_rejections=reasons,
                worker_max_rss_kib=client.get("rss:" + s.queue),
            )
    finally:
        factory.kw["bind"].dispose()
        client.close()


if __name__ == "__main__":
    from .config import Settings

    print(json.dumps(summary(Settings())))
