# Testing and Verification

This document explains how the project is tested, what the tests cover, and how the benchmark outputs
are verified. All commands are run from the project root (the folder containing `demo.py`). Only the
Python standard library is needed (`unittest`).

## 1. Running the tests

```bash
python -m unittest discover -s tests -t .            # the whole suite
python -m unittest tests.test_exact                  # one module
python -m unittest tests.test_exact.TestFailureTable # one test class
python -m unittest discover -s tests -t . -v         # verbose: one line per test
```

A successful full run ends with `OK`. Current state: **240 tests, all passing**, in about one minute on
the machine used for the benchmarks (CPython 3.13.18). Some tests print one-line summaries of how much
they checked, for example `[search exhaustive] 1274675 (pattern, text) pairs x 4 implementations/oracles`;
these lines are normal output.

## 2. Test count and coverage by module

| Module | Tests | What it covers |
|---|---|---|
| `tests/test_exact.py` | 27 | `naive_exact`, `kmp_failure`, `kmp_search`: empty pattern, hand-computed failure tables, known cases, comparison with `str.find`, comparison counts (naive n·m versus KMP at most 2n) |
| `tests/test_prev_table.py` | 12 | `build_A` (Table A): the paper's example `ABABCCBA → [1,2,1,2,5,5,4,3]`, 1-based reading, special shapes, comparison with an independent `str.rfind` oracle, comparison counts |
| `tests/test_compare.py` | 17 | `compare` (the Compare operation): paper example, shapes, exhaustive check against a bijection oracle *on inputs where Compare's precondition holds*, argument validation, costs |
| `tests/test_param_search.py` | 35 | `naive_param`, the reference parameterized failure function and search: empty pattern, failure table against the brute-force definition, known cases, edge cases, exhaustive small alphabets, seeded random tests, cost counts |
| `tests/test_window_opt.py` | 48 | the timeout guard (an infinite loop must be stopped, checked in a child process on every platform), `SlidingWindow` (its invariant is re-checked after every operation), `compare(..., window=...)`, invariants inside the real KMP loops, window versus no-window on exhaustive and random inputs, long texts, cost bounds (at most 4n window operations for a search, 4m for the failure function), signatures and edge cases |
| `tests/test_prev_table_fast.py` | 39 | `build_A_fast`: three-way agreement with `build_A` and the oracle, hashable non-string symbols, the unhashable-symbol fallback, exhaustive and random inputs, cost (2m dictionary operations), integration with the KMP functions (which table builder each path calls) |
| `tests/test_default_mode.py` | 29 | the public `use_window` keyword (default `False`, keyword-only), which code path each mode actually runs (spies on `SlidingWindow`, `compare`, `build_A`, `build_A_fast`), all modes agree, symbol requirements, independence of the reference functions, validation in every mode |
| `tests/test_demo.py` | 33 | the command-line demo: the three examples' output, scripted interactive sessions (empty input, invalid choices, quitting, end of input), command-line options and errors, the displayed cost lines against independently computed `Stats`, determinism, and real subprocess runs of `demo.py` |
| **Total** | **240** | |

**Independent oracles.** Algorithms are checked against references that do not share their logic, so a mistake
in an algorithm is not silently repeated in its test (`patmatch/oracle.py`):

* exact matching: Python's `str.find` (overlapping occurrences);
* Table A: `str.rfind` (the closest earlier equal symbol);
* p-matching: canonical first-appearance numbering, and a two-dictionary bijection check;
* the parameterized failure function: a brute-force implementation of its definition, testing every length `l`.

**Exhaustive and random inputs.** From the last full run: 1,274,675 (pattern, text) pairs over small alphabets
checked for the parameterized search; 624,041 Compare calls checked against the oracle; 23,490 patterns for the
failure table; 27,395 patterns for `build_A_fast`; 1,274,675 pairs for window versus no-window; and 6,000
seeded random cases (4,482 with occurrences, 787 with overlapping occurrences). Random tests use fixed seeds, so
runs are repeatable.

**Hang protection.** Every test that could loop forever carries a timeout (`tests/timeout_util.py`), so a buggy
loop fails a test instead of freezing the run. On Linux and macOS the guard uses `SIGALRM`. On Windows (no
`SIGALRM`) it uses a watcher thread that raises the same error inside the test thread, which interrupts
pure-Python loops. The test that checks the guard runs a real infinite loop in a **separate process** with a hard
30-second limit: if the guard failed, that child process is killed and the test fails instead of hanging the suite.
A guard cannot interrupt a single blocking C call (for example `time.sleep`) until it returns.

**What the suite does not do.** It does not test the benchmark harness itself; that is covered by the
verification and the output checker below. During development the tests were also tried against deliberately
injected bugs (for example the default reverted to window mode, or the window flag ignored) to confirm that they fail; those mutation
experiments were done interactively and are not part of the repository.

## 3. Benchmark verification

Benchmarks live outside the unit-test suite. Their correctness is established in two steps.

**Step 1: verification before timing** (automatic, every run of `benchmarks/run.py`). For every benchmark input,
before anything is timed, the runner checks that

* `naive_exact`, `kmp_search` (with and without a precomputed failure table) and Python's `str.find` agree;
* `build_A` and `build_A_fast` give the same table, and it equals the `str.rfind` oracle;
* the parameterized failure tables of the reference, default (table given and omitted) and window (table given
  and omitted) implementations are identical (and equal the brute-force definition when m ≤ 64);
* `naive_param`, the reference, the default (three call forms) and the window implementations return identical
  occurrence lists, which are in turn checked against the canonical-numbering oracle (when n·m ≤ 3,000,000;
  for larger inputs by checking 300 reported occurrences as true bijections and 200 random non-reported positions as
  non-matches, which is a sample, not a proof).

Any mismatch stops the run with an error before any timing. The standard profile verified 58 inputs.

**Step 2: the output checker.**

```bash
python benchmarks/check_results.py                       # checks benchmarks/results/
python benchmarks/check_results.py --dir quick_results   # checks any output folder
```

It exits with status 0 only if all 22 checks pass. The checks cover: the three output files exist; the CSV has
exactly the expected rows (no missing, extra or duplicate rows) and the JSON the same number; every row has
sane times (0 < min ≤ median ≤ max), status `ok`, at least 3 repeats and counters present; all algorithms of a family
report the same occurrence count per input; CSV and JSON agree on every field; one verification record per
input, agreeing with the timed rows; `report.md` equals the report regenerated from the JSON and from the CSV;
the numbers quoted in the report's prose (win/loss tallies, ratio ranges, the recommendation table) are
recomputed from the CSV by code that does not use the report generator; and reference/default rows never contain
window operations while window rows do.

To confirm that the checker is not vacuous, copies of a results folder were deliberately damaged (an edited
CSV time, a changed recommendation sentence, a deleted row) and the checker failed each time; that experiment was
manual and is not stored in the repository.

**Typical workflow.**

```bash
python -m unittest discover -s tests -t .                       # 240 tests, about one minute
python benchmarks/run.py --profile quick --out quick_results    # about 20 seconds
python benchmarks/check_results.py --dir quick_results          # 22 checks
python benchmarks/check_results.py                              # the reviewed standard results
```

The standard profile (`--profile standard`, about 10 minutes) produces the data in `benchmarks/results/`.
Do not run the benchmarks without `--out`, or the reviewed results are overwritten.

## 4. Limits of this verification

* Passing tests show agreement with the oracles on the inputs tried (exhaustive for small alphabets and
  lengths, seeded random beyond that); they do not prove correctness for all inputs.
* Benchmark timings are machine- and run-dependent; the checker verifies consistency of the files, not that the
  timings would be reproduced elsewhere. The operation counters are deterministic.
* Nothing here reproduces the paper's C++ experiments.
