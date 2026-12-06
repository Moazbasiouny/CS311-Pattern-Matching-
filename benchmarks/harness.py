"""Timing and environment helpers for the benchmark suite (standard library only)."""

import gc
import math
import os
import platform
import statistics
import sys
import time
from datetime import datetime, timezone


def measure(fn, *, min_repeats=3, max_repeats=15, budget=2.0,
            min_sample=0.005, slow=3.0, cap=30.0):
    """Time ``fn()`` repeatedly and return summary statistics (seconds per call).

    Protocol
      1. One warm-up call (untimed for statistics) that also tells us how long
         a call takes.
      2. If a call is shorter than ``min_sample`` seconds, each sample times
         ``number`` consecutive calls (like timeit's autorange) and divides.
      3. The number of samples is budget / sample-time, clamped to
         [min_repeats, max_repeats].
      4. A call that takes >= ``slow`` seconds reuses the warm-up as its first
         sample and takes min_repeats samples in total.
      5. A call slower than ``cap`` seconds is measured once and flagged
         "single-run-over-cap" (its median is that one run).

    The garbage collector is disabled while timing so collection pauses do not
    land inside a sample; it is re-enabled afterwards.
    """
    gc.collect()
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        t0 = time.perf_counter()
        fn()
        first = time.perf_counter() - t0
        if first > cap:
            return dict(status="single-run-over-cap", repeats=1, number=1,
                        median=first, minimum=first, maximum=first, samples=[first])
        number = 1
        if first < min_sample:
            number = min(int(math.ceil(min_sample / max(first, 1e-7))), 1_000_000)
        samples = []
        if first >= slow:
            samples.append(first)
            repeats = min_repeats
        else:
            repeats = max(min_repeats, min(max_repeats, int(budget / max(first * number, 1e-9))))
        while len(samples) < repeats:
            t0 = time.perf_counter()
            for _ in range(number):
                fn()
            samples.append((time.perf_counter() - t0) / number)
        return dict(status="ok", repeats=len(samples), number=number,
                    median=statistics.median(samples), minimum=min(samples),
                    maximum=max(samples), samples=samples)
    finally:
        if was_enabled:
            gc.enable()


def _cpu_model():
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            for line in f:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def environment(extra=None):
    """Facts a reader needs to judge (or repeat) the timings."""
    info = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python_version": sys.version.replace("\n", " "),
        "python_implementation": platform.python_implementation(),
        "python_executable": sys.executable,
        "os": platform.platform(),
        "machine": platform.machine(),
        "cpu_model": _cpu_model(),
        "cpu_count": os.cpu_count(),
        "load_average_at_start": (list(os.getloadavg()) if hasattr(os, "getloadavg") else None),
        "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED"),
        "hash_randomization_flag": sys.flags.hash_randomization,
        "optimize_flag": sys.flags.optimize,
        "timer": "time.perf_counter",
        "timer_resolution_s": time.get_clock_info("perf_counter").resolution,
        "gc_during_timing": "disabled (re-enabled between measurements)",
    }
    if extra:
        info.update(extra)
    return info
