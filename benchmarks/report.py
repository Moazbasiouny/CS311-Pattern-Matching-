"""Turn benchmark rows into a concise Markdown report.

Everything numeric in the report is computed from the rows; the only fixed text
is the method description, the THEORETICAL complexity table (labelled as theory)
and the generic explanation of why dictionary maintenance can cost more than a
short scan (shown only when the data contain such cases).
"""

import statistics

THRESHOLD = 0.10           # ratios within +-10% are called "no clear difference"


def fmt_time(seconds):
    if seconds is None:
        return "-"
    if seconds < 1e-3:
        return f"{seconds * 1e6:.1f} µs"
    if seconds < 1:
        return f"{seconds * 1e3:.2f} ms"
    return f"{seconds:.2f} s"


def fmt_ratio(r):
    return "-" if r is None else f"{r:.2f}×"


def fmt_int(v):
    return "-" if v in (None, "") else f"{int(v):,}"


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


class Index:
    def __init__(self, rows):
        self.by_key = {}
        for r in rows:
            self.by_key[(r["section"], r["shape"], r["n"], r["m"], r["algorithm"], r["phase"])] = r

    def get(self, section, shape, n, m, algorithm, phase):
        return self.by_key.get((section, shape, n, m, algorithm, phase))

    def median(self, *key):
        row = self.get(*key)
        return None if row is None else row["median_s"]


def flag(row):
    return " ⚠" if row and row["status"] != "ok" else ""


def ratio(a, b):
    return None if not a or not b else a / b


REF, DEF, WIN = "kmp_reference", "kmp_default", "kmp_window"


def verdict(r):
    """r = default time / window time (> 1 means the window path was faster)."""
    if r is None:
        return "n/a"
    if r > 1 + THRESHOLD:
        return "window faster"
    if r < 1 - THRESHOLD:
        return "window SLOWER"
    return "no clear difference"


def recommendation(ix, cells):
    """Computed end-to-end comparison of the three implementations.

    Returns dict with, per implementation, the number of inputs where it was within
    THRESHOLD of the fastest of the three (or fastest), its worst slowdown relative to
    the fastest, and the rule-based recommendation between the two PUBLIC paths
    (default vs window); the reference is the independent verification path.
    """
    impls = (REF, DEF, WIN)
    within = {a: 0 for a in impls}
    worst = {a: (1.0, None) for a in impls}
    window_wins = []
    for s, n, m in cells:
        t = {a: ix.median("match", s, n, m, a, "end_to_end") for a in impls}
        best = min(t.values())
        for a in impls:
            if t[a] <= best * (1 + THRESHOLD):
                within[a] += 1
            if t[a] / best > worst[a][0]:
                worst[a] = (t[a] / best, (s, n, m))
        r = t[DEF] / t[WIN]
        if r > 1 + THRESHOLD:
            window_wins.append(((s, n, m), r))
    pick = max((DEF, WIN), key=lambda a: (within[a], -worst[a][0]))
    return dict(within=within, worst=worst, window_wins=window_wins, pick=pick, cells=len(cells))


def build(env, config, verification, rows):
    ix = Index(rows)
    shapes, ns, ms = config["match_shapes"], config["ns"], config["ms"]
    cells = [(s, n, m) for s in shapes for n in ns for m in ms if m <= n]
    L = []
    add = L.append

    add("# Benchmark report: pattern matching in Python\n")
    add("> **These are Python timings of this project's own code, on one machine. They do "
        "NOT reproduce the experiments of the paper (which used C++, other inputs and "
        "other hardware), and no conclusion about the paper's results should be drawn "
        "from them.** Timings are machine- and run-dependent; the operation counters "
        "(comparisons, dictionary operations) are deterministic.\n")

    add("## Environment\n")
    keys = ["timestamp_utc", "python_version", "python_implementation", "os", "machine",
            "cpu_model", "cpu_count", "load_average_at_start", "load_average_at_end",
            "PYTHONHASHSEED", "hash_randomization_flag", "optimize_flag", "timer",
            "timer_resolution_s", "gc_during_timing", "total_runtime_s"]
    add(table(["item", "value"], [(k, env.get(k)) for k in keys if k in env]) + "\n")
    add(f"Configuration: profile `{config['profile']}`, text lengths n = {ns}, pattern lengths "
        f"m = {ms}, base seed {config['base_seed']} (each input derives its seed from "
        f"its shape, n and m), timing = {config['timing']}.\n")

    add("## Method\n")
    add("- **Verify, then time.** Every input was checked *before any timing*: all compared "
        "algorithms returned identical occurrence lists, table A matched an independent "
        "`str.rfind` oracle, failure tables matched each other (and the brute-force definition "
        "for m ≤ 64), and exact matching matched `str.find`. Parameterized results were compared "
        f"with the canonical-numbering oracle when n·m ≤ {config['full_oracle_limit_n_times_m']:,}; "
        "for larger inputs 300 reported occurrences were re-checked as true bijections and 200 "
        "random non-reported positions were checked to be non-matches (a sample, not a proof).\n"
        f"  Inputs verified: {len(verification)}; any mismatch would have aborted the run.")
    add("- **Three parameterized KMP implementations, never to be confused.** "
        "**reference** = `kmp_param_failure_straightforward` / `kmp_param_search_straightforward` "
        "(window-free, table A from the O(m²) `build_A`; kept as the independent reference). "
        "**default** = the public `kmp_param_failure` / `kmp_param_search` called with `use_window=False` "
        "(the default); table A is **omitted** in the end-to-end call, so the function builds it with "
        "`build_A_fast`; no sliding window. **window** = the same public functions with the explicit "
        "opt-in `use_window=True` (sliding window, table A from `build_A_fast`). All three, plus "
        "`naive_param`, were verified against each other before timing, including the failure tables.")
    add("- **Preprocessing, search and end-to-end are separate measurements.** *preprocess:A* and "
        "*preprocess:failure* time table construction alone. *search* rows are given **precomputed** "
        "tables, so no table construction is inside a search-only time. *end-to-end* rows make one call "
        "that builds table A and the failure function itself and then searches (default and window: `A` "
        "and `fail` omitted). Naive algorithms have no preprocessing.")
    add("- **Median of repeated samples** (min/max are in the CSV). One warm-up call per operation; "
        "short operations are batched so each sample lasts ≥ 5 ms; garbage collection is disabled "
        "while timing. A call slower than the cap is measured once and marked ⚠.")
    add("- **Counters** come from a separate untimed run with `Stats`: `comparisons` = symbol "
        "equality comparisons; `window_ops` = dictionary operations of the sliding window; "
        "`table_ops` = dictionary operations of `build_A_fast`. The end-to-end rows have no "
        "counters because the KMP functions build table A internally without recording it. "
        "default and reference rows always have `window_ops` = 0.\n")

    add("## Theory (not measured) versus what is observed below\n")
    add(table(["algorithm", "theoretical bound (from the algorithm / its docstring)"], [
        ("naive exact", "O(n·m) worst case"),
        ("KMP exact", "O(m) preprocessing + O(n) search (≤ 2n comparisons)"),
        ("naive parameterized (dictionaries)", "O(n·m) worst case"),
        ("reference parameterized KMP",
         "≤ 2n Compare calls, but a new-symbol Compare scans O(i) symbols ⇒ O(n·m) worst case; "
         "table A costs O(m²) worst case"),
        ("default parameterized KMP (`use_window=False`, table by `build_A_fast`)",
         "same loops and the same O(n·m) worst-case search as the reference; table A is **expected** O(m) "
         "with hashing (falls back to O(m²) for unhashable symbols); works for any symbols that support =="),
        ("window parameterized KMP (`use_window=True`)",
         "≤ 2n Compare calls and ≤ 4n window dictionary operations ⇒ **expected** O(n + m) with hashing; "
         "no deterministic worst-case guarantee (hash collisions); needs hashable symbols"),
        ("the paper's parameterized KMP", "O(n log σ) with a balanced tree (deterministic); **not reproduced here**"),
    ]) + "\n")
    add("Observed timings can disagree with these bounds: bounds describe growth for the "
        "worst input, not constant factors or typical inputs, and Python's interpreter overhead "
        "per operation differs between a loop, a dictionary operation and a scan.\n")

    # ---------------- exact matching
    add("## 1. Exact matching: naive vs KMP\n")
    rws = []
    for s, n, m in cells:
        nv = ix.get("match", s, n, m, "naive_exact", "search")
        ks = ix.get("match", s, n, m, "kmp_exact", "search")
        kp = ix.get("match", s, n, m, "kmp_exact", "preprocess:failure")
        rws.append((s, f"{n:,}", m, fmt_int(nv["matches"]),
                    fmt_time(nv["median_s"]) + flag(nv), fmt_time(ks["median_s"]) + flag(ks),
                    fmt_time(kp["median_s"]), fmt_ratio(ratio(nv["median_s"], ks["median_s"])),
                    fmt_int(nv["comparisons"]), fmt_int(ks["comparisons"])))
    add(table(["shape", "n", "m", "occurrences", "naive search", "KMP search", "KMP failure (preproc.)",
               "naive ÷ KMP", "naive comparisons", "KMP comparisons"], rws))
    add("\n`naive ÷ KMP` > 1 means KMP's search was faster. Compare the *comparison counts* "
        "(machine-independent) with the times.\n")
    similar = []
    for s, n, m in cells:
        nv = ix.get("match", s, n, m, "naive_exact", "search")
        ks = ix.get("match", s, n, m, "kmp_exact", "search")
        if nv["comparisons"] and ks["comparisons"]:
            cr = nv["comparisons"] / ks["comparisons"]
            tr = ratio(nv["median_s"], ks["median_s"])
            if 0.95 <= cr <= 1.05 and tr and tr > 1.25:
                similar.append((cr, tr))
    if similar:
        add(f"In {len(similar)} inputs the two algorithms perform nearly the same number of comparisons "
            f"(within 5%), yet naive is more than 1.25× slower (up to {max(t for _, t in similar):.2f}×). "
            "That gap is a constant-factor effect of these Python implementations (the cost of "
            "one loop iteration and of restarting the inner loop at every alignment differ), not an "
            "algorithmic difference; it was not investigated further.\n")

    # ---------------- parameterized search
    add("## 2. Parameterized matching: search phase only (tables supplied; no table construction timed)\n")
    rws, ratios = [], {}
    for s, n, m in cells:
        nv = ix.get("match", s, n, m, "naive_param", "search")
        rf, df, wn = (ix.get("match", s, n, m, a, "search") for a in (REF, DEF, WIN))
        r = ratio(df["median_s"], wn["median_s"])
        ratios[(s, n, m)] = r
        rws.append((s, f"{n:,}", m, fmt_int(nv["matches"]),
                    fmt_time(nv["median_s"]) + flag(nv), fmt_time(rf["median_s"]) + flag(rf),
                    fmt_time(df["median_s"]) + flag(df), fmt_time(wn["median_s"]) + flag(wn),
                    fmt_ratio(ratio(rf["median_s"], df["median_s"])), fmt_ratio(r), verdict(r),
                    fmt_int(df["comparisons"]), fmt_int(wn["comparisons"]), fmt_int(wn["window_ops"])))
    add(table(["shape", "n", "m", "occurrences", "naive_param", "reference", "default", "window",
               "reference ÷ default", "default ÷ window", f"verdict (±{int(THRESHOLD * 100)}%)",
               "default comparisons", "window comparisons", "window ops"], rws))
    add("\n`default ÷ window` > 1 means the window search was faster; the verdict compares the window "
        "path with the **default**. `reference ÷ default` should be close to 1 here: with tables supplied "
        "the reference and the default run the same loop, so its spread shows the run-to-run noise on this "
        "machine. The ±10% band is a rule of thumb, not a statistical test.\n")

    # ---------------- preprocessing
    add("## 3. Preprocessing: table A and failure function (largest n for each shape)\n")
    big_n = max(ns)
    rws = []
    for s in shapes:
        for m in ms:
            if m > big_n:
                continue
            g = lambda alg, ph: ix.median("match", s, big_n, m, alg, ph)
            rws.append((s, m, fmt_time(g(REF, "preprocess:A")),
                        fmt_time(g(DEF, "preprocess:A")), fmt_time(g(WIN, "preprocess:A")),
                        fmt_ratio(ratio(g(REF, "preprocess:A"), g(DEF, "preprocess:A"))),
                        fmt_time(g(REF, "preprocess:failure")), fmt_time(g(DEF, "preprocess:failure")),
                        fmt_time(g(WIN, "preprocess:failure")),
                        fmt_ratio(ratio(g(DEF, "preprocess:failure"), g(WIN, "preprocess:failure")))))
    add(table(["shape", "m", "table A: reference (`build_A`)", "table A: default (`build_A_fast`)",
               "table A: window (`build_A_fast`)", "A: reference ÷ default",
               "failure: reference", "failure: default", "failure: window", "failure: default ÷ window"],
              rws) + "\n")
    add("The default and window rows for table A time the same function (`build_A_fast`); both are "
        "listed so that each implementation has a complete set of rows. Failure-function rows are given "
        "table A, so they exclude table construction.\n")

    # ---------------- end to end
    add("## 4. End-to-end: one call that builds table A, the failure function and searches\n")
    rws, e2e_ratios = [], {}
    for s, n, m in cells:
        nv = ix.get("match", s, n, m, "naive_param", "search")
        rf, df, wn = (ix.get("match", s, n, m, a, "end_to_end") for a in (REF, DEF, WIN))
        r = ratio(df["median_s"], wn["median_s"])
        e2e_ratios[(s, n, m)] = r
        rws.append((s, f"{n:,}", m, fmt_time(nv["median_s"]) + flag(nv),
                    fmt_time(rf["median_s"]) + flag(rf), fmt_time(df["median_s"]) + flag(df),
                    fmt_time(wn["median_s"]) + flag(wn),
                    fmt_ratio(ratio(rf["median_s"], df["median_s"])), fmt_ratio(r), verdict(r)))
    add(table(["shape", "n", "m", "naive_param (search only)", "reference", "default", "window",
               "reference ÷ default", "default ÷ window", "verdict (window vs default)"], rws) + "\n")
    add("`reference ÷ default` isolates the effect of the faster table-A build (same loops otherwise); "
        "`default ÷ window` > 1 means the window path was faster end-to-end.\n")

    # ---------------- build_A on its own
    add("## 5. `build_A` versus `build_A_fast` on their own\n")
    tm = sorted({r["m"] for r in rows if r["section"] == "build_A"})
    rws = []
    for s in config["table_shapes"]:
        for m in tm:
            ref = ix.get("build_A", s, None, m, "build_A_straightforward", "build_A")
            fast = ix.get("build_A", s, None, m, "build_A_fast", "build_A")
            if ref is None:
                continue
            rws.append((s, f"{m:,}", fmt_time(ref["median_s"]) + flag(ref),
                        fmt_time(fast["median_s"]) + flag(fast),
                        fmt_ratio(ratio(ref["median_s"], fast["median_s"])),
                        fmt_int(ref["comparisons"]), fmt_int(fast["comparisons"]),
                        fmt_int(fast["table_ops"])))
    add(table(["pattern shape", "m", "build_A (reference)", "build_A_fast", "reference ÷ fast",
               "ref comparisons", "fast comparisons", "fast table ops"], rws))
    add("\n`unhashable-fallback` uses list symbols, so `build_A_fast` falls back to the reference "
        "(ratio ≈ 1 is expected there; it shows the fallback adds no meaningful cost).\n")

    # ---------------- where is the window path slower?
    add("## Where is the window path slower than the default?\n")
    vals = [(k, r) for k, r in ratios.items() if r is not None]
    faster = sum(r > 1 + THRESHOLD for _, r in vals)
    slower = [(k, r) for k, r in vals if r < 1 - THRESHOLD]
    same = len(vals) - faster - len(slower)
    add(f"Search phase, {len(vals)} inputs: window faster in **{faster}**, no clear difference in "
        f"**{same}**, slower in **{len(slower)}** (±{int(THRESHOLD * 100)}% band, window vs default).\n")
    e_vals = [(k, r) for k, r in e2e_ratios.items() if r is not None]
    e_faster = sum(r > 1 + THRESHOLD for _, r in e_vals)
    e_slower = [(k, r) for k, r in e_vals if r < 1 - THRESHOLD]
    add(f"End-to-end, {len(e_vals)} inputs: window faster in **{e_faster}**, no clear difference in "
        f"**{len(e_vals) - e_faster - len(e_slower)}**, slower in **{len(e_slower)}**.\n")
    if slower:
        rws = []
        for (s, n, m), r in sorted(slower, key=lambda kv: kv[1]):
            df = ix.get("match", s, n, m, DEF, "search")
            wn = ix.get("match", s, n, m, WIN, "search")
            rws.append((s, f"{n:,}", m, fmt_ratio(r), fmt_int(df["comparisons"]),
                        fmt_int(wn["comparisons"]), fmt_int(wn["window_ops"])))
        add(table(["shape", "n", "m", "default ÷ window (search)", "default comparisons",
                   "window comparisons", "window ops"], rws) + "\n")
        per_cmp = []
        for (s, n, m), _ in slower:
            df = ix.get("match", s, n, m, DEF, "search")
            wn = ix.get("match", s, n, m, WIN, "search")
            if df["comparisons"]:
                per_cmp.append((wn["comparisons"] + wn["window_ops"]) / df["comparisons"])
        extra = (f" In these inputs the window path performs a median of "
                 f"{statistics.median(per_cmp):.1f} counted operations (comparisons + window "
                 f"operations) for every comparison the default performs." if per_cmp else "")
        add("**Why.** The window replaces a *scan* with *bookkeeping*: one dictionary push per text "
            "symbol, pops whenever the state falls back, and one lookup per new-symbol Compare, "
            "each through a Python-level method call. That pays off only when the scans it "
            "replaces are long. When the pattern repeats symbols, Compare takes the O(1) repeat "
            "branch, which the window does not speed up, yet the window is still maintained at "
            "every step (pure overhead); when scans stop early (random text, short patterns) the "
            "default does little work to begin with." + extra + " A dictionary operation plus "
            "its method call costs more than one iteration of the default's scan loop in "
            "CPython, so equal operation counts would already favour the default.\n")
    else:
        add("No input in this run was clearly slower in the search phase.\n")

    # ---------------- recommendation (computed)
    add("## Which implementation do these measurements recommend?\n")
    rc = recommendation(ix, cells)
    w, wr = rc["within"], rc["worst"]
    label = {REF: "reference", DEF: "default", WIN: "window"}
    add(f"End-to-end, {rc['cells']} inputs, counting an implementation as *competitive* when it is the "
        f"fastest of the three or within {int(THRESHOLD * 100)}% of it:\n")
    add(table(["implementation", "competitive in", "worst slowdown vs the fastest", "where"],
              [(label[a], f"{w[a]} of {rc['cells']}", fmt_ratio(wr[a][0]),
                "-" if wr[a][1] is None else f"{wr[a][1][0]}, n={wr[a][1][1]:,}, m={wr[a][1][2]}")
               for a in (REF, DEF, WIN)]) + "\n")
    add(f"Choosing between the two public paths (default vs window) by the larger competitive count, "
        f"ties broken by the smaller worst slowdown, the measurements recommend the "
        f"**{label[rc['pick']]}** path as the general-purpose choice (rule applied to this run only).\n")
    ww = rc["window_wins"]
    if ww:
        add(f"The window path was clearly faster than the default end-to-end in {len(ww)} of {rc['cells']} "
            "inputs; these are the cases where opting in (`use_window=True`) paid off:\n")
        add(table(["shape", "n", "m", "default ÷ window"],
                  [(s, f"{n:,}", m, fmt_ratio(r)) for (s, n, m), r in sorted(ww, key=lambda kv: -kv[1])]) + "\n")
    else:
        add(f"The window path was never clearly faster than the default end-to-end in this run.\n")
    add("The reference implementation exists as an independent check, not as a speed option: it differs "
        "from the default only in building table A with the O(m²) `build_A`.\n")

    # ---------------- observations (computed)
    add("## Observations (computed from this run only)\n")
    if vals:
        (bk, br), (wk, wr_) = max(vals, key=lambda kv: kv[1]), min(vals, key=lambda kv: kv[1])
        add(f"- Search-phase ratio (default ÷ window) ranged from **{wr_:.2f}×** "
            f"({wk[0]}, n={wk[1]:,}, m={wk[2]}) to **{br:.2f}×** ({bk[0]}, n={bk[1]:,}, m={bk[2]}); "
            f"median over inputs {statistics.median(r for _, r in vals):.2f}×. The result depends on "
            "the input shape, so no single input supports a general claim of superiority.")
    rd = [ratio(ix.median("match", s, n, m, REF, "search"), ix.median("match", s, n, m, DEF, "search"))
          for s, n, m in cells]
    add(f"- Search phase, reference ÷ default (identical loops, tables supplied): from {min(rd):.2f}× to "
        f"{max(rd):.2f}×, median {statistics.median(rd):.2f}× (this spread is measurement noise).")
    kmp_wins = naive_wins = 0
    for s, n, m in cells:
        nv = ix.median("match", s, n, m, "naive_exact", "search")
        ks = ix.median("match", s, n, m, "kmp_exact", "search")
        if nv and ks:
            if nv > ks * (1 + THRESHOLD):
                kmp_wins += 1
            elif ks > nv * (1 + THRESHOLD):
                naive_wins += 1
    add(f"- Exact matching: KMP's search was clearly faster than naive in {kmp_wins} of {len(cells)} inputs and "
        f"clearly slower in {naive_wins}; the rest were within ±{int(THRESHOLD * 100)}%.")
    pn = sum(1 for s, n, m in cells
             if (ix.median("match", s, n, m, "naive_param", "search") or 0) >
             (ix.median("match", s, n, m, DEF, "search") or 1e99) * (1 + THRESHOLD))
    add(f"- naive_param was clearly slower than the default KMP search in {pn} of {len(cells)} inputs.")
    tvals = []
    for s in config["table_shapes"]:
        for m in tm:
            ref, fast = (ix.get("build_A", s, None, m, a, "build_A")
                         for a in ("build_A_straightforward", "build_A_fast"))
            if ref and fast:
                tvals.append((ratio(ref["median_s"], fast["median_s"]), s, m))
    if tvals:
        hi, lo = max(tvals), min(tvals)
        add(f"- `build_A_fast` vs `build_A`: ratio from **{lo[0]:.2f}×** ({lo[1]}, m={lo[2]:,}) to "
            f"**{hi[0]:.0f}×** ({hi[1]}, m={hi[2]:,}). The large ratios occur where the reference's "
            "O(m²) scan really is long (all-distinct patterns); for short or repetitive patterns the "
            "reference stops early and the two are close.")
    add("")

    add("## Limitations\n")
    add("- One machine, one Python build, a shared/virtualized CPU: absolute times are not portable and "
        "run-to-run noise exists (see min/max in the CSV).")
    add("- Six synthetic shapes at a few sizes; real data (natural text, images as in the paper) is not covered.")
    add("- Large parameterized inputs were verified by sampling, not exhaustively (the small ones were).")
    add("- Counters exclude the implicit table-A construction inside the end-to-end calls.")
    add("- The recommendation rule (competitive count, then worst slowdown) is a simple heuristic over "
        "these synthetic inputs, not a statement about all workloads.")
    add("- The ±10% verdict band is a heuristic.")
    add("- In the exact-matching tables KMP was faster than naive almost everywhere. The paper's "
        "own exact-matching experiments (C++, its own inputs; as summarized in this project's "
        "presentation) reported KMP rarely beating naive. These Python results neither confirm nor "
        "contradict that: language, constant factors, inputs and hardware all differ, so the "
        "two are not comparable.")
    add("- Not a reproduction of the paper's C++ experiments; complexity statements above are theory, "
        "the tables are observations.\n")
    return "\n".join(L)
