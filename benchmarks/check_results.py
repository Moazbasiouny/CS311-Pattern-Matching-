#!/usr/bin/env python3
"""Check that a benchmark output folder is complete and self-consistent.

    python benchmarks/check_results.py                       # benchmarks/results/
    python benchmarks/check_results.py --dir path/to/folder

Checks (exit code 0 only if all pass)
  1. results.csv, results.json and report.md exist and are non-empty.
  2. COMPLETENESS: every (input, algorithm, phase) the configuration implies is
     present exactly once; nothing extra.
  3. ROW SANITY: min <= median <= max, positive times, enough repeats, status ok,
     counters present where expected, occurrence counts consistent per input.
  4. CSV == JSON, field by field (times to the 9 significant digits the CSV keeps).
  5. VERIFICATION records: one per input; occurrence counts agree with the rows.
  6. report.md == report regenerated from results.json (exact text), and from the
     CSV rows (a stricter test of rounding agreement).
  7. HEADLINE NUMBERS in report.md (win/loss counts, extreme ratios, the computed
     recommendation table) recomputed here, from the CSV only, with code that does
     not use report.py.
  8. IMPLEMENTATION SEPARATION: reference and default rows never have window
     operations; window search rows always do; verification records state that all
     parameterized paths and failure tables were compared.
"""

import argparse
import csv
import json
import math
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import report                                                       # noqa: E402

THRESHOLD = 0.10
PHASES = [("naive_exact", "search"), ("kmp_exact", "preprocess:failure"), ("kmp_exact", "search"),
          ("kmp_exact", "end_to_end"), ("naive_param", "search"),
          ("kmp_reference", "preprocess:A"), ("kmp_reference", "preprocess:failure"),
          ("kmp_reference", "search"), ("kmp_reference", "end_to_end"),
          ("kmp_default", "preprocess:A"), ("kmp_default", "preprocess:failure"),
          ("kmp_default", "search"), ("kmp_default", "end_to_end"),
          ("kmp_window", "preprocess:A"), ("kmp_window", "preprocess:failure"),
          ("kmp_window", "search"), ("kmp_window", "end_to_end")]
NO_COUNTERS = {"end_to_end"}
EXACT = {"naive_exact", "kmp_exact"}


class Checker:
    def __init__(self):
        self.failures, self.passed = [], []

    def check(self, name, ok, detail=""):
        (self.passed if ok else self.failures).append(name if ok else f"{name}: {detail}")
        print(("  ok   " if ok else "  FAIL ") + name + ("" if ok else f"  -> {detail}"))


def blank(v):
    return "" if v is None else str(v)


def load(folder):
    with open(os.path.join(folder, "results.csv"), newline="", encoding="utf-8") as f:
        csv_rows = list(csv.DictReader(f))
    with open(os.path.join(folder, "results.json"), encoding="utf-8") as f:
        js = json.load(f)
    with open(os.path.join(folder, "report.md"), encoding="utf-8") as f:
        md = f.read()
    return csv_rows, js, md


def expected_keys(config):
    keys = set()
    for s in config["match_shapes"]:
        for n in config["ns"]:
            for m in config["ms"]:
                if m <= n:
                    for algo, phase in PHASES:
                        keys.add(("match", s, str(n), str(m), algo, phase))
    for s in config["table_shapes"]:
        for m in config["table_ms"]:
            if s == "unhashable-fallback" and m > 1000:
                continue
            for algo in ("build_A_straightforward", "build_A_fast"):
                keys.add(("build_A", s, "", str(m), algo, "build_A"))
    return keys


def headline_numbers(csv_rows, config):
    """Recompute, from the CSV alone, the numbers report.md states in prose."""
    med = {(r["section"], r["shape"], r["n"], r["m"], r["algorithm"], r["phase"]): float(r["median_s"])
           for r in csv_rows}
    cells = [(s, str(n), str(m)) for s in config["match_shapes"] for n in config["ns"]
             for m in config["ms"] if m <= n]

    def tally(phase):
        ratios = [med[("match", s, n, m, "kmp_default", phase)] /
                  med[("match", s, n, m, "kmp_window", phase)] for s, n, m in cells]
        return (sum(r > 1 + THRESHOLD for r in ratios),
                sum(1 - THRESHOLD <= r <= 1 + THRESHOLD for r in ratios),
                sum(r < 1 - THRESHOLD for r in ratios)), ratios
    search, search_ratios = tally("search")
    e2e, _ = tally("end_to_end")
    kmp_wins = sum(med[("match", s, n, m, "naive_exact", "search")] >
                   med[("match", s, n, m, "kmp_exact", "search")] * (1 + THRESHOLD) for s, n, m in cells)
    naive_wins = sum(med[("match", s, n, m, "kmp_exact", "search")] >
                     med[("match", s, n, m, "naive_exact", "search")] * (1 + THRESHOLD) for s, n, m in cells)
    naive_param_slower = sum(med[("match", s, n, m, "naive_param", "search")] >
                             med[("match", s, n, m, "kmp_default", "search")] * (1 + THRESHOLD)
                             for s, n, m in cells)
    rd = [med[("match", s, n, m, "kmp_reference", "search")] /
          med[("match", s, n, m, "kmp_default", "search")] for s, n, m in cells]
    # recommendation table: competitive counts and worst slowdowns, end-to-end
    impls = ("kmp_reference", "kmp_default", "kmp_window")
    within = dict.fromkeys(impls, 0)
    worst = dict.fromkeys(impls, 1.0)
    window_clear_wins = 0
    for s, n, m in cells:
        t = {a: med[("match", s, n, m, a, "end_to_end")] for a in impls}
        best = min(t.values())
        for a in impls:
            within[a] += t[a] <= best * (1 + THRESHOLD)
            worst[a] = max(worst[a], t[a] / best)
        window_clear_wins += t["kmp_default"] / t["kmp_window"] > 1 + THRESHOLD
    pick = max(("kmp_default", "kmp_window"), key=lambda a: (within[a], -worst[a]))
    return dict(cells=len(cells), search=search, e2e=e2e, kmp_wins=kmp_wins, naive_wins=naive_wins,
                naive_param_slower=naive_param_slower, min_ratio=min(search_ratios),
                max_ratio=max(search_ratios), median_ratio=statistics.median(search_ratios),
                ref_default=(min(rd), max(rd), statistics.median(rd)),
                within=within, worst=worst, pick=pick, window_clear_wins=window_clear_wins)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", default=os.path.join(HERE, "results"))
    args = ap.parse_args(argv)
    c = Checker()
    print(f"checking {args.dir}")

    # 1. files
    names = ("results.csv", "results.json", "report.md")
    present = {n: os.path.isfile(os.path.join(args.dir, n)) and os.path.getsize(os.path.join(args.dir, n)) > 0
               for n in names}
    c.check("all three output files exist and are non-empty", all(present.values()), str(present))
    if not all(present.values()):
        return 1
    csv_rows, js, md = load(args.dir)
    config, rows, verification = js["config"], js["results"], js["verification"]

    # 2. completeness
    want = expected_keys(config)
    got = [(r["section"], r["shape"], blank(r["n"]), str(r["m"]), r["algorithm"], r["phase"]) for r in csv_rows]
    c.check(f"CSV has exactly the {len(want)} expected rows", len(got) == len(want) and set(got) == want,
            f"{len(got)} rows, missing {len(want - set(got))}, extra {len(set(got) - want)}")
    c.check("no duplicate (input, algorithm, phase) rows", len(set(got)) == len(got))
    c.check("JSON has the same number of rows as CSV", len(rows) == len(csv_rows), f"{len(rows)} vs {len(csv_rows)}")

    # 3. row sanity
    bad = []
    for r in csv_rows:
        lo, med, hi = float(r["min_s"]), float(r["median_s"]), float(r["max_s"])
        if not (0 < lo <= med <= hi) or not math.isfinite(hi):
            bad.append(("bad times", r["shape"], r["n"], r["m"], r["algorithm"], r["phase"]))
        if r["status"] != "ok" or int(r["repeats"]) < 3:
            bad.append(("status/repeats", r["shape"], r["n"], r["m"], r["algorithm"], r["phase"], r["status"], r["repeats"]))
        if r["phase"] not in NO_COUNTERS and r["comparisons"] == "" and r["table_ops"] == "":
            bad.append(("missing counters", r["shape"], r["n"], r["m"], r["algorithm"], r["phase"]))
        if r["phase"] in ("search", "end_to_end") and r["matches"] == "":
            bad.append(("missing matches", r["shape"], r["n"], r["m"], r["algorithm"], r["phase"]))
    c.check("every row: 0 < min <= median <= max, status ok, >= 3 repeats, counters/matches present",
            not bad, str(bad[:3]))
    per_cell = {}
    for r in csv_rows:
        if r["section"] == "match" and r["matches"] != "":
            fam = "exact" if r["algorithm"] in EXACT else "param"
            per_cell.setdefault((r["shape"], r["n"], r["m"], fam), set()).add(r["matches"])
    c.check("all algorithms of a family report the same occurrence count per input",
            all(len(v) == 1 for v in per_cell.values()),
            str([k for k, v in per_cell.items() if len(v) != 1][:3]))

    # 4. CSV == JSON
    diffs = []
    for a, b in zip(csv_rows, rows):
        for key in a:
            if key in ("median_s", "min_s", "max_s"):
                ok = math.isclose(float(a[key]), float(b[key]), rel_tol=1e-8)
            else:
                ok = a[key] == blank(b.get(key))
            if not ok:
                diffs.append((a["shape"], a["n"], a["m"], a["algorithm"], a["phase"], key, a[key], b.get(key)))
    c.check("CSV and JSON agree on every field of every row", not diffs, f"{len(diffs)} differences, e.g. {diffs[:2]}")

    # 5. verification records
    n_inputs = len([1 for s in config["match_shapes"] for n in config["ns"] for m in config["ms"] if m <= n]) + \
        len([1 for s in config["table_shapes"] for m in config["table_ms"]
             if not (s == "unhashable-fallback" and m > 1000)])
    c.check(f"{n_inputs} verification records, each with oracle coverage",
            len(verification) == n_inputs and all(v.get("oracle_coverage") for v in verification),
            f"{len(verification)} records")
    mism = []
    csv_matches = {(r["shape"], r["n"], r["m"], r["algorithm"]): r["matches"] for r in csv_rows if r["phase"] == "search"}
    for v in verification:
        if v["kind"] == "match":
            e = csv_matches[(v["shape"], str(v["n"]), str(v["m"]), "kmp_exact")]
            if e != str(v["exact_occurrences"]):
                mism.append((v["shape"], v["n"], v["m"], "kmp_exact"))
            for algo in ("naive_param", "kmp_reference", "kmp_default", "kmp_window"):
                p = csv_matches[(v["shape"], str(v["n"]), str(v["m"]), algo)]
                if p != str(v["param_occurrences"]):
                    mism.append((v["shape"], v["n"], v["m"], algo))
    c.check("verification occurrence counts equal the timed rows' counts", not mism, str(mism[:3]))

    # 6. report text
    from_json = report.build(js["environment"], config, verification, rows)
    c.check("report.md equals the report regenerated from results.json (exact text)", md == from_json,
            "texts differ (was report.md edited by hand, or built from older data?)")
    typed = []
    for r in csv_rows:
        t = dict(r)
        for key in ("median_s", "min_s", "max_s"):
            t[key] = float(r[key])
        t["n"] = int(r["n"]) if r["n"] != "" else None
        t["m"] = int(r["m"])
        t["repeats"] = int(r["repeats"])
        for key in ("matches", "comparisons", "window_ops", "table_ops"):
            t[key] = int(r[key]) if r[key] != "" else None
        typed.append(t)
    from_csv = report.build(js["environment"], config, verification, typed)
    if md == from_csv:
        c.check("report.md also equals the report regenerated from results.csv", True)
    else:
        a, b = md.split("\n"), from_csv.split("\n")
        n_diff = sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b))
        c.check("report.md also equals the report regenerated from results.csv", False,
                f"{n_diff} lines differ (CSV keeps 9 significant digits)")

    # 7. headline numbers, recomputed from the CSV without report.py
    h = headline_numbers(csv_rows, config)
    f_, s_, l_ = h["search"]
    pat = (rf"Search phase, {h['cells']} inputs: window faster in \*\*{f_}\*\*, no clear difference in "
           rf"\*\*{s_}\*\*, slower in \*\*{l_}\*\*")
    c.check(f"report prose: search phase {f_} faster / {s_} same / {l_} slower (recomputed from CSV)",
            re.search(pat, md) is not None)
    f_, s_, l_ = h["e2e"]
    pat = (rf"End-to-end, {h['cells']} inputs: window faster in \*\*{f_}\*\*, no clear difference in "
           rf"\*\*{s_}\*\*, slower in \*\*{l_}\*\*")
    c.check(f"report prose: end-to-end {f_} faster / {s_} same / {l_} slower (recomputed from CSV)",
            re.search(pat, md) is not None)
    pat = (rf"ranged from \*\*{h['min_ratio']:.2f}×\*\*.*to \*\*{h['max_ratio']:.2f}×\*\*.*"
           rf"median over inputs {h['median_ratio']:.2f}×")
    c.check(f"report prose: ratio range {h['min_ratio']:.2f}x to {h['max_ratio']:.2f}x, median {h['median_ratio']:.2f}x",
            re.search(pat, md) is not None)
    pat = (rf"KMP's search was clearly faster than naive in {h['kmp_wins']} of {h['cells']} inputs and "
           rf"clearly slower in {h['naive_wins']}")
    c.check(f"report prose: exact KMP faster in {h['kmp_wins']}, slower in {h['naive_wins']} of {h['cells']}",
            re.search(pat, md) is not None)
    pat = rf"naive_param was clearly slower than the default KMP search in {h['naive_param_slower']} of {h['cells']}"
    c.check(f"report prose: naive_param slower than default in {h['naive_param_slower']} of {h['cells']}",
            re.search(pat, md) is not None)

    lo, hi, med_ = h["ref_default"]
    pat = (rf"reference ÷ default \(identical loops, tables supplied\): from {lo:.2f}× to "
           rf"{hi:.2f}×, median {med_:.2f}×")
    c.check(f"report prose: reference/default search ratio {lo:.2f}x to {hi:.2f}x, median {med_:.2f}x",
            re.search(pat, md) is not None)
    names = {"kmp_reference": "reference", "kmp_default": "default", "kmp_window": "window"}
    ok = True
    for a in names:
        row = rf"\| {names[a]} \| {h['within'][a]} of {h['cells']} \| {h['worst'][a]:.2f}× \|"
        ok = ok and re.search(row, md) is not None
    c.check("report recommendation table: competitive counts and worst slowdowns recomputed from CSV "
            + str({names[a]: (h['within'][a], round(h['worst'][a], 2)) for a in names}), ok)
    c.check(f"report recommends the {names[h['pick']]} path (recomputed from CSV)",
            f"recommend the **{names[h['pick']]}** path as the general-purpose choice" in md)
    if h["window_clear_wins"]:
        pat = rf"clearly faster than the default end-to-end in {h['window_clear_wins']} of {h['cells']}"
    else:
        pat = r"never clearly faster than the default end-to-end"
    c.check(f"report prose: window clearly faster end-to-end in {h['window_clear_wins']} of {h['cells']}",
            re.search(pat, md) is not None)

    # 8. implementation separation and verification records
    sep = []
    for r in csv_rows:
        if r["algorithm"] in ("kmp_reference", "kmp_default") and r["phase"] != "end_to_end" and \
                r["window_ops"] not in ("", "0"):
            sep.append(("window ops in a window-free row", r["algorithm"], r["phase"], r["shape"], r["n"], r["m"]))
        if r["algorithm"] == "kmp_window" and r["phase"] in ("search", "preprocess:failure") and \
                (r["window_ops"] in ("", "0")):
            sep.append(("no window ops in a window row", r["algorithm"], r["phase"], r["shape"], r["n"], r["m"]))
    c.check("reference/default rows have no window operations; window search/failure rows have some",
            not sep, str(sep[:3]))
    badv = [(v["shape"], v["n"], v["m"]) for v in verification
            if v["kind"] == "match" and (v.get("failure_tables") != "identical" or v.get("param_paths_compared", 0) < 8)]
    c.check("every match verification record: failure tables identical, all parameterized paths compared",
            not badv, str(badv[:3]))

    print(f"\n{len(c.passed)} checks passed, {len(c.failures)} failed")
    return 0 if not c.failures else 1


if __name__ == "__main__":
    sys.exit(main())
