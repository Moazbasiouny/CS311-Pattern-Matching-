#!/usr/bin/env python3
"""Run ALL benchmarks with one command:

    python benchmarks/run.py                 # standard profile (several minutes)
    python benchmarks/run.py --profile quick # small smoke run (about 15 seconds)
    python benchmarks/run.py --report-only   # rebuild report.md from saved results.json

Outputs (default folder benchmarks/results/):
    results.csv    one row per (input, algorithm, phase) with medians and counters
    results.json   the same rows plus environment, configuration and verification
    report.md      concise human-readable report generated from those rows

What is compared
    exact matching         naive_exact  vs  kmp_search (preprocessing separate)
    parameterized matching naive_param  vs  three KMP implementations:
        reference  kmp_param_*_straightforward   (window-free, table A from build_A)
        default    kmp_param_*(...)              (use_window=False, A omitted => build_A_fast)
        window     kmp_param_*(..., use_window=True)  (SlidingWindow, build_A_fast)
    table A                build_A (O(m^2) reference)  vs  build_A_fast, on their own

Order of work
    1. Verify EVERY input: all compared algorithms must return identical results
       (and agree with independent oracles) before anything is timed.  Any
       mismatch aborts the run with a non-zero exit code.
    2. Time each operation; preprocessing and search are timed separately, plus
       an end-to-end call.  Median of repeated samples is reported.
    3. Write CSV, JSON and the report.

These are Python timings of this project's code.  They do NOT reproduce the
paper's C++ experiments.  The benchmarks live outside the unit-test suite.
"""

import argparse
import csv
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import harness                                                     # noqa: E402
import report                                                      # noqa: E402
import workloads                                                   # noqa: E402
from patmatch import (Stats, build_A_fast, build_A_straightforward,   # noqa: E402
                      kmp_failure, kmp_param_failure,
                      kmp_param_failure_straightforward, kmp_param_search,
                      kmp_param_search_straightforward, kmp_search,
                      naive_exact, naive_param)
from patmatch.oracle import (find_all_overlapping, find_all_p_matches,    # noqa: E402
                             p_match_bijection, param_failure_by_definition,
                             prev_table_by_definition)

PROFILES = {
    "standard": dict(ns=[10_000, 100_000], ms=[8, 64, 256],
                     table_ms=[100, 1000, 4000, 10000],
                     timing=dict(min_repeats=3, max_repeats=15, budget=2.0)),
    "quick": dict(ns=[2_000, 10_000], ms=[8, 32], table_ms=[100, 1000],
                  timing=dict(min_repeats=3, max_repeats=5, budget=0.2)),
}
FULL_ORACLE_LIMIT = 3_000_000          # n*m up to this: compare with the O(n*m) oracle
CSV_FIELDS = ["section", "shape", "n", "m", "seed", "algorithm", "phase", "status",
              "repeats", "number_per_sample", "median_s", "min_s", "max_s",
              "matches", "comparisons", "window_ops", "table_ops"]


def log(msg):
    print(msg, file=sys.stderr, flush=True)


class VerificationError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise VerificationError(message)


# --------------------------------------------------------------------------
# Step 1: verification (nothing is timed here)
# --------------------------------------------------------------------------
def verify_match_cell(shape, n, m):
    pattern, text, seed = workloads.make_match_case(shape, n, m)
    where = f"{shape} n={n} m={m}"

    exact = naive_exact(pattern, text)
    require(exact == kmp_search(pattern, text), f"{where}: naive_exact != kmp_search")
    require(exact == kmp_search(pattern, text, kmp_failure(pattern)),
            f"{where}: kmp_search with precomputed failure differs")
    require(exact == find_all_overlapping(pattern, text), f"{where}: exact != str.find oracle")

    a_ref, a_fast = build_A_straightforward(pattern), build_A_fast(pattern)
    require(a_ref == a_fast, f"{where}: build_A != build_A_fast")
    require(a_ref == prev_table_by_definition(pattern), f"{where}: build_A != rfind oracle")
    f_ref = kmp_param_failure_straightforward(pattern, a_ref)
    f_win = kmp_param_failure(pattern, a_fast, use_window=True)
    f_def = kmp_param_failure(pattern, a_fast)                    # default, A given
    require(f_ref == f_win, f"{where}: reference and window failure tables differ")
    require(f_ref == f_def, f"{where}: default failure table (A given) differs")
    require(f_ref == kmp_param_failure(pattern), f"{where}: default failure table (A omitted) differs")
    require(f_ref == kmp_param_failure(pattern, use_window=True),
            f"{where}: window failure table (A omitted) differs")
    if m <= 64:
        require(f_ref == param_failure_by_definition(pattern), f"{where}: failure != definition")

    naive = naive_param(pattern, text)
    results = {
        "kmp_reference": kmp_param_search_straightforward(pattern, text, f_ref, a_ref),
        "kmp_reference (end-to-end)": kmp_param_search_straightforward(pattern, text),
        "kmp_window": kmp_param_search(pattern, text, f_win, a_fast, use_window=True),
        "kmp_window (end-to-end)": kmp_param_search(pattern, text, use_window=True),
        # the public DEFAULT (use_window=False, A omitted => build_A_fast)
        "kmp_default": kmp_param_search(pattern, text, f_def, a_fast),
        "kmp_default (end-to-end)": kmp_param_search(pattern, text),
        "kmp_default (reference tables given)": kmp_param_search(pattern, text, f_ref, a_ref),
    }
    for name, found in results.items():
        require(found == naive, f"{where}: {name} != naive_param")

    if n * m <= FULL_ORACLE_LIMIT:
        require(naive == find_all_p_matches(pattern, text), f"{where}: != canonical oracle")
        oracle = "full"
    else:
        rng = random.Random(seed)
        hits = naive
        sample = hits[:100] + hits[-100:] + rng.sample(hits, min(100, len(hits)))
        for s in sample:
            require(p_match_bijection(pattern, text[s:s + m]), f"{where}: bogus occurrence {s}")
        reported = set(hits)
        for _ in range(200):
            s = rng.randrange(n - m + 1)
            if s not in reported:
                require(not p_match_bijection(pattern, text[s:s + m]), f"{where}: missed occurrence {s}")
        oracle = "sampled"
    return dict(kind="match", shape=shape, n=n, m=m, seed=seed,
                exact_occurrences=len(exact), param_occurrences=len(naive),
                param_paths_compared=len(results) + 1, failure_tables="identical",
                oracle_coverage=oracle)


def verify_table_pattern(shape, m):
    pattern, seed = workloads.make_table_pattern(shape, m)
    where = f"build_A {shape} m={m}"
    ref, fast = build_A_straightforward(pattern), build_A_fast(pattern)
    require(ref == fast, f"{where}: build_A != build_A_fast")
    if isinstance(pattern, str):
        require(ref == prev_table_by_definition(pattern), f"{where}: != rfind oracle")
        oracle = "rfind oracle"
    else:                                   # all-distinct list symbols: table must be 1..m
        require(ref == list(range(1, m + 1)), f"{where}: wrong table for distinct symbols")
        oracle = "known answer (all distinct)"
    return dict(kind="table", shape=shape, n=None, m=m, seed=seed, oracle_coverage=oracle)


# --------------------------------------------------------------------------
# Step 2: timing
# --------------------------------------------------------------------------
class Recorder:
    def __init__(self, timing):
        self.rows = []
        self.timing = timing

    def op(self, base, algorithm, phase, fn, stats_fn=None, matches=None):
        res = harness.measure(fn, **self.timing)
        counters = {}
        if stats_fn is not None:                  # separate, untimed counting run
            s = Stats()
            stats_fn(s)
            counters = dict(comparisons=s.comparisons, window_ops=s.window_ops,
                            table_ops=s.table_ops)
        row = dict(base, algorithm=algorithm, phase=phase, status=res["status"],
                   repeats=res["repeats"], number_per_sample=res["number"],
                   median_s=res["median"], min_s=res["minimum"], max_s=res["maximum"],
                   matches=matches, **counters)
        self.rows.append(row)


def time_match_cell(rec, info):
    shape, n, m = info["shape"], info["n"], info["m"]
    pattern, text, seed = workloads.make_match_case(shape, n, m)
    base = dict(section="match", shape=shape, n=n, m=m, seed=seed)
    fe = kmp_failure(pattern)
    a_ref, a_fast = build_A_straightforward(pattern), build_A_fast(pattern)
    f_ref = kmp_param_failure_straightforward(pattern, a_ref)
    f_win = kmp_param_failure(pattern, a_fast, use_window=True)
    f_def = kmp_param_failure(pattern, a_fast)
    ex, pm = info["exact_occurrences"], info["param_occurrences"]

    # exact matching: preprocessing (failure function) is separate from search
    rec.op(base, "naive_exact", "search", lambda: naive_exact(pattern, text),
           lambda s: naive_exact(pattern, text, s), ex)
    rec.op(base, "kmp_exact", "preprocess:failure", lambda: kmp_failure(pattern),
           lambda s: kmp_failure(pattern, s))
    rec.op(base, "kmp_exact", "search", lambda: kmp_search(pattern, text, fe),
           lambda s: kmp_search(pattern, text, fe, s), ex)
    rec.op(base, "kmp_exact", "end_to_end", lambda: kmp_search(pattern, text), None, ex)

    # parameterized matching
    rec.op(base, "naive_param", "search", lambda: naive_param(pattern, text),
           lambda s: naive_param(pattern, text, s), pm)
    rec.op(base, "kmp_reference", "preprocess:A", lambda: build_A_straightforward(pattern),
           lambda s: build_A_straightforward(pattern, s))
    rec.op(base, "kmp_reference", "preprocess:failure",
           lambda: kmp_param_failure_straightforward(pattern, a_ref),
           lambda s: kmp_param_failure_straightforward(pattern, a_ref, s))
    rec.op(base, "kmp_reference", "search",
           lambda: kmp_param_search_straightforward(pattern, text, f_ref, a_ref),
           lambda s: kmp_param_search_straightforward(pattern, text, f_ref, a_ref, s), pm)
    rec.op(base, "kmp_reference", "end_to_end",
           lambda: kmp_param_search_straightforward(pattern, text), None, pm)
    # default: use_window=False.  Preprocessing rows give tables explicitly; the
    # end-to-end row omits A, so the function builds it with build_A_fast itself.
    rec.op(base, "kmp_default", "preprocess:A", lambda: build_A_fast(pattern),
           lambda s: build_A_fast(pattern, s))
    rec.op(base, "kmp_default", "preprocess:failure",
           lambda: kmp_param_failure(pattern, a_fast),
           lambda s: kmp_param_failure(pattern, a_fast, s))
    rec.op(base, "kmp_default", "search",
           lambda: kmp_param_search(pattern, text, f_def, a_fast),
           lambda s: kmp_param_search(pattern, text, f_def, a_fast, s), pm)
    rec.op(base, "kmp_default", "end_to_end",
           lambda: kmp_param_search(pattern, text), None, pm)
    # window: use_window=True (explicit opt-in)
    rec.op(base, "kmp_window", "preprocess:A", lambda: build_A_fast(pattern),
           lambda s: build_A_fast(pattern, s))
    rec.op(base, "kmp_window", "preprocess:failure",
           lambda: kmp_param_failure(pattern, a_fast, use_window=True),
           lambda s: kmp_param_failure(pattern, a_fast, s, use_window=True))
    rec.op(base, "kmp_window", "search",
           lambda: kmp_param_search(pattern, text, f_win, a_fast, use_window=True),
           lambda s: kmp_param_search(pattern, text, f_win, a_fast, s, use_window=True), pm)
    rec.op(base, "kmp_window", "end_to_end",
           lambda: kmp_param_search(pattern, text, use_window=True), None, pm)


def time_table_pattern(rec, info):
    shape, m = info["shape"], info["m"]
    pattern, seed = workloads.make_table_pattern(shape, m)
    base = dict(section="build_A", shape=shape, n=None, m=m, seed=seed)
    rec.op(base, "build_A_straightforward", "build_A",
           lambda: build_A_straightforward(pattern),
           lambda s: build_A_straightforward(pattern, s))
    rec.op(base, "build_A_fast", "build_A", lambda: build_A_fast(pattern),
           lambda s: build_A_fast(pattern, s))


# --------------------------------------------------------------------------
def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            out = dict(row)
            for key in ("median_s", "min_s", "max_s"):
                out[key] = f"{row[key]:.9g}"
            writer.writerow(out)


def parse_args(argv):
    p = argparse.ArgumentParser(description="Run all pattern-matching benchmarks.")
    p.add_argument("--profile", choices=sorted(PROFILES), default="standard")
    p.add_argument("--out", default=os.path.join(HERE, "results"),
                   help="output folder (default: benchmarks/results)")
    p.add_argument("--max-run-seconds", type=float, default=30.0,
                   help="a single call slower than this is measured once and flagged")
    p.add_argument("--report-only", action="store_true",
                   help="rebuild report.md from an existing results.json in --out (no timing)")
    p.add_argument("--no-reexec", action="store_true",
                   help="do not restart with PYTHONHASHSEED=0 (default restarts for repeatability)")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if os.environ.get("PYTHONHASHSEED") is None and not args.no_reexec:
        env = dict(os.environ, PYTHONHASHSEED="0")      # str hashing becomes deterministic
        os.execve(sys.executable, [sys.executable, os.path.abspath(__file__)] + sys.argv[1:], env)

    if args.report_only:                       # regenerate the text from saved data
        with open(os.path.join(args.out, "results.json"), encoding="utf-8") as f:
            saved = json.load(f)
        with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as f:
            f.write(report.build(saved["environment"], saved["config"],
                                 saved["verification"], saved["results"]))
        log(f"[report] rebuilt {os.path.join(args.out, 'report.md')} from results.json")
        return 0

    profile = PROFILES[args.profile]
    timing = dict(profile["timing"], cap=args.max_run_seconds)
    started = time.perf_counter()
    config = dict(profile=args.profile, ns=profile["ns"], ms=profile["ms"],
                  table_ms=profile["table_ms"], match_shapes=workloads.MATCH_SHAPES,
                  table_shapes=workloads.TABLE_SHAPES, base_seed=workloads.BASE_SEED,
                  timing=timing, full_oracle_limit_n_times_m=FULL_ORACLE_LIMIT)
    env = harness.environment()
    os.makedirs(args.out, exist_ok=True)

    # ---- step 1: verify everything before any timing ------------------------------------
    match_cells = [(s, n, m) for s in workloads.MATCH_SHAPES
                   for n in profile["ns"] for m in profile["ms"] if m <= n]
    table_cells = [(s, m) for s in workloads.TABLE_SHAPES for m in profile["table_ms"]
                   if not (s == "unhashable-fallback" and m > 1000)]
    log(f"[verify] {len(match_cells)} matching inputs, {len(table_cells)} table inputs")
    verification = []
    try:
        for cell in match_cells:
            verification.append(verify_match_cell(*cell))
        for cell in table_cells:
            verification.append(verify_table_pattern(*cell))
    except VerificationError as err:
        log(f"VERIFICATION FAILED, nothing was timed: {err}")
        return 2
    log(f"[verify] all {len(verification)} inputs agree across algorithms and oracles")

    # ---- step 2: timing -----------------------------------------------------------------
    rec = Recorder(timing)
    infos = [v for v in verification if v["kind"] == "match"]
    for i, info in enumerate(infos, 1):
        log(f"[time] matching {i}/{len(infos)}  {info['shape']}  n={info['n']}  m={info['m']}  "
            f"({time.perf_counter() - started:.0f}s elapsed)")
        time_match_cell(rec, info)
    tinfos = [v for v in verification if v["kind"] == "table"]
    for i, info in enumerate(tinfos, 1):
        log(f"[time] build_A {i}/{len(tinfos)}  {info['shape']}  m={info['m']}  "
            f"({time.perf_counter() - started:.0f}s elapsed)")
        time_table_pattern(rec, info)

    # ---- step 3: outputs ----------------------------------------------------------------
    env["total_runtime_s"] = round(time.perf_counter() - started, 1)
    env["load_average_at_end"] = list(os.getloadavg()) if hasattr(os, "getloadavg") else None
    # Quantize timings ONCE to the 9 significant digits the CSV keeps, so that the
    # CSV, the JSON and the report are all built from exactly the same numbers.
    for row in rec.rows:
        for key in ("median_s", "min_s", "max_s"):
            row[key] = float(f"{row[key]:.9g}")
    write_csv(os.path.join(args.out, "results.csv"), rec.rows)
    with open(os.path.join(args.out, "results.json"), "w", encoding="utf-8") as f:
        json.dump(dict(environment=env, config=config, verification=verification,
                       results=rec.rows), f, indent=1, ensure_ascii=False)
    with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report.build(env, config, verification, rec.rows))
    log(f"[done] {len(rec.rows)} rows in {env['total_runtime_s']} s -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
