import json
import logging
import time
from uuid import UUID

from celery import Celery
from celery.signals import worker_ready, worker_shutdown
from redis import Redis

from .capacity import workers
from .config import Settings
from .db import sessions
from .jobs import reconcile, run
from .storage import storage

cfg = Settings()
logging.getLogger("stitchai").setLevel(cfg.log_level)
url = cfg.redis_url.get_secret_value()
app = Celery("stitchai", broker=url)
app.conf.update(
    task_default_queue=cfg.queue,
    task_ignore_result=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    worker_concurrency=workers(cfg),
    task_soft_time_limit=cfg.timeout,
    task_time_limit=cfg.timeout + 10,
    worker_max_tasks_per_child=25,
    worker_max_memory_per_child=cfg.worker_memory_kib,
    broker_connection_timeout=3,
    task_publish_retry=False,
    accept_content=["json"],
)


@worker_ready.connect
@worker_shutdown.connect
def lifecycle(signal=None, **kwargs):
    logging.getLogger("stitchai").info(
        json.dumps(
            {
                "event": signal.name if signal else "worker",
                "configured": cfg.concurrency,
                "allowed": workers(cfg),
            }
        )
    )


@app.task(name="stitchai.process")
def digitize(id, number):
    factory = sessions(cfg)
    try:
        run(factory, cfg, storage(cfg), UUID(id), number)
    finally:
        factory.kw["bind"].dispose()
        try:
            import resource

            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            with Redis.from_url(
                url, socket_timeout=0.3, socket_connect_timeout=0.3
            ) as broker:
                broker.setex("rss:" + cfg.queue, 3600, peak)
        except Exception:
            logging.warning('{"error":"RSS_UNAVAILABLE"}')


def dispatch():
    factory = sessions(cfg)
    broker = Redis.from_url(url, socket_timeout=3)
    while True:
        try:
            # Cap stale broker copies during a worker outage. PostgreSQL retains every request.
            active = cfg.active if broker.llen(cfg.queue) < 100 else 0
            reconcile(
                factory, digitize.delay, active, cfg.service_active, cfg.large_active
            )
            broker.setex("dispatcher:" + cfg.queue, 15, "up")
        except Exception:
            logging.error('{"error":"DISPATCH_UNAVAILABLE"}')
        time.sleep(0.5)


if __name__ == "__main__":
    dispatch()
