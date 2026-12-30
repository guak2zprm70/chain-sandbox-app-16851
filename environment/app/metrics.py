"""Small in process metrics for migration runs.

Counters and timers give the operations summary a stable shape
without pulling in a metrics library. Every run records how many
records landed in each bucket and how long the stages took.
"""

import time


class Counter:
    def __init__(self):
        self._values = {}

    def increment(self, name, amount=1):
        self._values[name] = self._values.get(name, 0) + amount
        return self._values[name]

    def value(self, name):
        return self._values.get(name, 0)

    def snapshot(self):
        return dict(sorted(self._values.items()))

    def reset(self):
        self._values = {}


class Timer:
    def __init__(self):
        self._started = None
        self._elapsed = {}

    def start(self, name):
        self._started = (name, time.perf_counter())

    def stop(self):
        if self._started is None:
            return 0.0
        name, began = self._started
        elapsed = time.perf_counter() - began
        self._elapsed[name] = self._elapsed.get(name, 0.0) + elapsed
        self._started = None
        return elapsed

    def snapshot(self):
        return {name: round(value, 6)
                for name, value in sorted(self._elapsed.items())}


class RunMetrics:
    """Counters plus timers for one migration run."""

    def __init__(self):
        self.counters = Counter()
        self.timer = Timer()

    def record_result(self, result):
        summary = result.get("summary", {})
        for key in ("input_count", "settled_count", "pending_count",
                    "rejected_count", "duplicate_count", "orphaned_count"):
            self.counters.increment(key, summary.get(key, 0))
        return self.snapshot()

    def snapshot(self):
        return {
            "counters": self.counters.snapshot(),
            "timers_seconds": self.timer.snapshot(),
        }


def bucket_shares(summary):
    """Share of input records per terminal bucket, as percentages."""
    total = summary.get("input_count") or 0
    shares = {}
    for key in ("settled_count", "pending_count", "rejected_count",
                "duplicate_count", "orphaned_count"):
        shares[key] = round(100.0 * summary.get(key, 0) / total, 3) \
            if total else 0.0
    return shares
