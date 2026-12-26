"""How much one computer runs at once, and which waiting job comes next.

Everything here is cheap and gives the same answer for the same input. See
docs/HOSTED_SCHEDULING.md.
"""

import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

# Celery's own process and room for the system, beside the jobs.
RESERVE_MIB = 256
# Of 20 measured pictures, the three with at most 40 KB of file inside the crop took at
# most 45 s and 340 MB. Above it, times went from 27 to 155 s and memory up to 783 MB.
# Pixels and proportions said nothing about the time.
SMALL_BYTES = 40 * 1024


def _read(path):
    try:
        return Path(path).read_text("ascii").split()
    except (OSError, ValueError):
        return []


def memory_mib(root="/sys/fs/cgroup"):
    """What the jobs of this container may use together, or None if nothing says it."""
    found = [v for v in _read(root + "/memory.max") if v.isdigit()]
    if found:
        return max(0, int(found[0]) // 2**20 - RESERVE_MIB)
    try:
        # Not on Windows, where only the setting counts.
        whole = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")  # type: ignore[attr-defined]
    except (AttributeError, OSError, ValueError):
        return None
    return max(0, whole // 2**20 - RESERVE_MIB)


def processors(root="/sys/fs/cgroup"):
    allowed = getattr(os, "sched_getaffinity", None)
    n = len(allowed(0)) if allowed else os.cpu_count() or 1
    quota = _read(root + "/cpu.max")
    if len(quota) == 2 and quota[0].isdigit() and int(quota[1]) > 0:
        n = min(n, int(quota[0]) // int(quota[1]))
    return max(1, n)


def workers(cfg, memory=None, cpus=None):
    """Jobs one worker runs at once: as configured, if memory and processors allow it."""
    if memory is None:
        memory = cfg.memory_budget_mib or memory_mib()
    limits = [cfg.concurrency, cpus or processors()]
    if memory is not None:
        limits.append(memory * 1024 // cfg.worker_memory_kib)
    return max(1, min(limits))


def is_large(config, size, width, height):
    """Whether a job may need most of a computer, from what the database knows.

    Flat color regions have small limits of their own. For everything read as objects,
    only the amount of picture data inside the crop counts.
    """
    if config.get("interpretation", "regions") == "regions":
        return False
    share = 1.0
    if config.get("crop"):
        x0, y0, x1, y1 = config["crop"]
        share = max(0, x1 - x0) * max(0, y1 - y0) / max(1, width * height)
    return size * min(1.0, share) > SMALL_BYTES


@dataclass(frozen=True)
class Waiting:
    id: object
    person: object
    large: bool = False


def choose(waiting, busy, active, service=None, large=None):
    """The jobs to start now. `waiting` is oldest first, `busy` is (person, large).

    Whoever has the fewest jobs under way comes first, then the oldest job. A large job
    that has to wait lets smaller ones pass.
    """
    under_way = Counter(person for person, _ in busy)
    heavy = sum(is_big for _, is_big in busy)
    room = len(waiting) if service is None else service - len(busy)
    rest, out = list(waiting), []
    while len(out) < room:
        free = [
            j
            for j in rest
            if under_way[j.person] < active
            and not (j.large and large is not None and heavy >= large)
        ]
        if not free:
            break
        best = min(free, key=lambda j: under_way[j.person])
        rest.remove(best)
        out.append(best)
        under_way[best.person] += 1
        heavy += best.large
    return out
