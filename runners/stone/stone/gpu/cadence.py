"""Absolute 25 Hz release and completion stamps for scored control cycles.

The release clock never slides to accommodate late steps. A cycle can
take less than 40 ms and still miss its deadline because of earlier work.
These paced trials must stay separate from maximum-throughput measurements.
"""

import time

import numpy as np

PERIOD_NS = 40_000_000


def timed_steps(
    n, advance, synchronize, *, clock=time.perf_counter_ns, wait=time.sleep
):
    """Run every action once, then return integer host times relative to start."""
    if n < 1:
        raise ValueError("expected a nonempty control trajectory")
    bounds = np.empty((n, 2), dtype=np.int64)
    begin = clock()
    for k in range(n):
        release = begin + k * PERIOD_NS
        now = clock()
        while now < release:
            wait((release - now) * 1e-9)
            now = clock()
        bounds[k, 0] = now - begin
        advance(k)
        synchronize()
        bounds[k, 1] = clock() - begin
    return begin * 1e-9, (begin + int(bounds[-1, 1])) * 1e-9, bounds


def periods(bounds):
    """Return completion intervals, inclusive of idle time, in seconds."""
    return np.diff(bounds[:, 1], prepend=np.int64(0)) * 1e-9


def analyze(bounds, stages):
    """Recompute missed slots and uninterrupted backlog from raw times."""
    n = len(bounds)
    if (
        n < 1
        or bounds.shape != (n, 2)
        or bounds.dtype != np.int64
        or not stages
        or list(stages.values()) != sorted(set(stages.values()))
        or min(stages.values()) < 1
        or max(stages.values()) != n
    ):
        raise ValueError("expected one pair of clock samples per control step")
    start, end = bounds.T
    release = np.arange(n, dtype=np.int64) * PERIOD_NS
    if np.any(start < release) or np.any(end <= start) or np.any(start[1:] < end[:-1]):
        raise ValueError("early dispatch, clock reversal or overlapping cycles")
    late = np.maximum(end - release - PERIOD_NS, 0)
    active = end - start

    def metrics(i, j):
        delay = late[i:j]
        hits = np.flatnonzero(delay == 0)
        return {
            "steps": j - i,
            "on_time": int(hits.size),
            "on_time_pct": 100.0 * hits.size / (j - i),
            "max_late_ms": int(delay.max()) / 1e6,
            "longest_late_streak": int(np.diff(np.r_[-1, hits, j - i]).max() - 1),
            "active_p95_ms": float(np.percentile(active[i:j], 95)) / 1e6,
        }

    parts = {}
    i = 0
    for name, j in stages.items():
        parts[name] = metrics(i, j)
        i = j
    return {
        **metrics(0, n),
        "period_ns": PERIOD_NS,
        "max_late_step": int(late.argmax() + 1) if late.any() else None,
        "final_late_ms": int(late[-1]) / 1e6,
        "active_within_40ms": int(np.count_nonzero(active <= PERIOD_NS)),
        "idle_s": (int(end[-1]) - int(active.sum())) * 1e-9,
        "phases": parts,
    }
