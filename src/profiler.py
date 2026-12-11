from __future__ import annotations

import math
import sys
import time
from contextlib import contextmanager
from typing import Any, Iterator

from sortedcontainers import SortedDict


class Profiler:
    """Collects nanosecond-resolution timing samples by operation name."""

    def __init__(self):
        self._samples: dict[str, list[int]] = {}  # name -> list of durations (ns)

    def record(self, name: str, duration_ns: int) -> None:
        if name not in self._samples:
            self._samples[name] = []
        self._samples[name].append(duration_ns)

    @contextmanager
    def measure(self, name: str) -> Iterator[None]:
        t0 = time.perf_counter_ns()
        yield
        self.record(name, time.perf_counter_ns() - t0)

    def report(self, file=sys.stderr) -> None:
        if not self._samples:
            return
        print("\n===== Profiler Report =====", file=file)
        # Group by prefix (component.operation)
        for name in sorted(self._samples):
            samples = self._samples[name]
            count = len(samples)
            if count == 0:
                continue
            samples_sorted = sorted(samples)
            mean = sum(samples_sorted) / count
            p90 = _percentile(samples_sorted, 90)
            p99 = _percentile(samples_sorted, 99)
            print(
                f"  {name:40s}  count={count:>8d}  "
                f"mean={_fmt_ns(mean)}  p90={_fmt_ns(p90)}  p99={_fmt_ns(p99)}",
                file=file,
            )
        print("===========================\n", file=file)


def _percentile(sorted_samples: list[int], pct: int) -> float:
    n = len(sorted_samples)
    idx = (pct / 100) * (n - 1)
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return float(sorted_samples[lo])
    frac = idx - lo
    return sorted_samples[lo] * (1 - frac) + sorted_samples[hi] * frac


def _fmt_ns(ns: float) -> str:
    if ns < 1_000:
        return f"{ns:7.0f} ns"
    elif ns < 1_000_000:
        return f"{ns / 1_000:7.2f} us"
    elif ns < 1_000_000_000:
        return f"{ns / 1_000_000:7.2f} ms"
    else:
        return f"{ns / 1_000_000_000:7.3f} s "


# ── Proxy wrappers for data structure profiling ──


class ProfiledDict:
    """Wraps a dict and records per-operation timings to a Profiler."""

    def __init__(self, profiler: Profiler, prefix: str):
        self._d: dict = {}
        self._p = profiler
        self._pfx = prefix

    def _record(self, op: str, duration_ns: int):
        self._p.record(f"{self._pfx}.{op}", duration_ns)

    def __contains__(self, key) -> bool:
        t0 = time.perf_counter_ns()
        result = key in self._d
        self._record("contains", time.perf_counter_ns() - t0)
        return result

    def __getitem__(self, key):
        t0 = time.perf_counter_ns()
        result = self._d[key]
        self._record("get", time.perf_counter_ns() - t0)
        return result

    def __setitem__(self, key, value):
        t0 = time.perf_counter_ns()
        self._d[key] = value
        self._record("set", time.perf_counter_ns() - t0)

    def __delitem__(self, key):
        t0 = time.perf_counter_ns()
        del self._d[key]
        self._record("del", time.perf_counter_ns() - t0)

    def __len__(self) -> int:
        return len(self._d)

    def pop(self, key, *args):
        t0 = time.perf_counter_ns()
        result = self._d.pop(key, *args)
        self._record("pop", time.perf_counter_ns() - t0)
        return result

    def get(self, key, default=None):
        t0 = time.perf_counter_ns()
        result = self._d.get(key, default)
        self._record("get", time.perf_counter_ns() - t0)
        return result


class ProfiledSortedDict:
    """Wraps a SortedDict and records per-operation timings to a Profiler."""

    def __init__(self, profiler: Profiler, prefix: str):
        self._d: SortedDict = SortedDict()
        self._p = profiler
        self._pfx = prefix

    def _record(self, op: str, duration_ns: int):
        self._p.record(f"{self._pfx}.{op}", duration_ns)

    def __contains__(self, key) -> bool:
        t0 = time.perf_counter_ns()
        result = key in self._d
        self._record("contains", time.perf_counter_ns() - t0)
        return result

    def __getitem__(self, key):
        t0 = time.perf_counter_ns()
        result = self._d[key]
        self._record("get", time.perf_counter_ns() - t0)
        return result

    def __setitem__(self, key, value):
        t0 = time.perf_counter_ns()
        self._d[key] = value
        self._record("set", time.perf_counter_ns() - t0)

    def __delitem__(self, key):
        t0 = time.perf_counter_ns()
        del self._d[key]
        self._record("del", time.perf_counter_ns() - t0)

    def __bool__(self) -> bool:
        return bool(self._d)

    def __len__(self) -> int:
        return len(self._d)

    def keys(self):
        t0 = time.perf_counter_ns()
        result = self._d.keys()
        self._record("keys", time.perf_counter_ns() - t0)
        return result

    def islice(self, start=None, stop=None):
        t0 = time.perf_counter_ns()
        result = self._d.islice(start, stop)
        self._record("islice", time.perf_counter_ns() - t0)
        return result
