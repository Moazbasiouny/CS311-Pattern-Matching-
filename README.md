# Exact and Parameterized Pattern Matching with Automata

**CS311 individual project, Innovation University (Cairo), by Moaz Ahmed Ibrahim Mohamed Elbasiouny.**
A from-scratch Python implementation of the methodology described in

> Ora Amir, Amihood Amir, Aviezri Fraenkel, David Sarne,
> *On the Practical Power of Automata in Pattern Matching*,
> arXiv:2207.08120; published in *SN Computer Science* 5, 400 (2024), DOI 10.1007/s42979-024-02679-7.

The code in this repository was written independently for this course. It is **not** the authors'
code, and its benchmarks are Python timings of this project, **not** a reproduction of the paper's
C++ experiments (see [Benchmark findings](#benchmark-findings) and [docs/COMPLEXITY.md](docs/COMPLEXITY.md)).

## Contents

1. [Overview and objectives](#overview-and-objectives)
2. [Features and matching modes](#features-and-matching-modes)
3. [Project structure](#project-structure)
4. [Requirements and setup](#requirements-and-setup)
5. [Commands: demo, tests, benchmarks](#commands-demo-tests-benchmarks)
6. [Sample input and output](#sample-input-and-output)
7. [Core concepts](#core-concepts)
8. [Reference, default and window modes](#reference-default-and-window-modes)
9. [Complexity summary](#complexity-summary)
10. [Benchmark findings](#benchmark-findings)
11. [Known limitations](#known-limitations)
12. [Further documentation](#further-documentation)

## Overview and objectives

*Exact* matching asks where a pattern occurs in a text symbol for symbol. *Parameterized*
matching (p-matching) asks a different question: does some one-to-one renaming of the pattern's
symbols turn it into the text window? For example `ABAB` p-matches `XYXY` and `QRQR`, but not `XXYY`.
The paper shows that the classical Knuth-Morris-Pratt (KMP) automaton can solve this problem when
the equality test is replaced by an operation called **Compare**, which relies on a precomputed
**Table A**.

Objectives of this project:

* implement exact matching (naive and KMP) and parameterized matching (naive and KMP with Compare);
* keep every implementation short, commented and explainable in an oral presentation;
* use only the Python standard library;
* check every implementation against independent oracles (`str.find`, canonical numbering, a
  two-dictionary bijection test, brute-force definitions);
* study, with reproducible benchmarks, when an optional sliding-window optimization helps;
* provide a command-line demo.

The project uses the single-alphabet model in which **every symbol is a parameter**. The empty
pattern is rejected everywhere with `ValueError("pattern must be non-empty")`.

## Features and matching modes

| Mode | Functions (package `patmatch`) | Notes |
|---|---|---|
| Exact, naive | `naive_exact` | tries every alignment |
| Exact, KMP | `kmp_failure`, `kmp_search` | failure function + automaton |
| Parameterized, naive | `naive_param` | two dictionaries (a bijection check) per window |
| Parameterized, **reference** | `kmp_param_failure_straightforward`, `kmp_param_search_straightforward` | window-free; table A from the O(m²) `build_A`; kept as the independent reference |
| Parameterized, **default** | `kmp_param_failure`, `kmp_param_search` (`use_window=False`) | window-free; table A from `build_A_fast` when not supplied |
| Parameterized, **window** | the same two functions with `use_window=True` | sliding window (`SlidingWindow`); table A from `build_A_fast` |
| Building blocks | `build_A`, `build_A_straightforward`, `build_A_fast`, `compare`, `SlidingWindow`, `Stats` | `Stats` counts comparisons and dictionary operations |

Also included: a command-line demo (`demo.py`), a unit-test suite (`tests/`), independent oracles
(`patmatch/oracle.py`, used by the tests and by the benchmark verification), and a reproducible
benchmark suite (`benchmarks/`).

## Project structure

```text
cs311_patmatch/
├── README.md                    this file
├── demo.py                      command-line demo (interactive menu, examples, direct options)
├── patmatch/                    the implementation (standard library only)
│   ├── __init__.py              public names
│   ├── exact.py                 naive_exact, kmp_failure, kmp_search
│   ├── prev_table.py            build_A (reference), build_A_fast
│   ├── parameterized.py         compare, naive_param, reference / default / window KMP
│   ├── window.py                SlidingWindow (frequency dictionary of the last k text symbols)
│   ├── stats.py                 Stats: comparison / dictionary-operation counters
│   └── oracle.py                independent reference solutions used by tests and benchmarks
├── tests/                       unit tests (240), run with unittest
├── benchmarks/
│   ├── run.py                   runs verification, then all benchmarks; writes CSV, JSON, report
│   ├── workloads.py             deterministic inputs (fixed seeds)
│   ├── harness.py               timing and environment helpers
│   ├── report.py                builds report.md from the measured rows
│   ├── check_results.py         checks that CSV, JSON and report.md are complete and agree
│   └── results/                 results of the standard profile (results.csv, results.json, report.md)
└── docs/
    ├── ALGORITHM_EXPLANATION.md step-by-step explanation with worked examples
    ├── COMPLEXITY.md            complexity table: theory versus measurement
    └── TESTING.md               how the project is tested and checked
```

## Requirements and setup

* Python 3 (developed and tested with CPython 3.13.18 on Linux). **No third-party packages.**
* No installation step. Open a terminal in the project folder (the one containing `demo.py`) and run
  the commands below; all of them are meant to be run from that folder.
* The test suite guards against infinite loops with a per-test timeout: Unix signals on Linux/macOS, a
  watcher thread on Windows. The infinite-loop test itself runs in a separate process with a hard limit.

## Commands: demo, tests, benchmarks

All commands are run from the project root.

**Demo** (details in [Sample input and output](#sample-input-and-output)):

```bash
python demo.py                  # interactive menu: 3 examples, or your own text and pattern
python demo.py --example 1      # exact matching with overlapping occurrences
python demo.py --example 2      # parameterized matching with repeated symbols
python demo.py --example 3      # parameterized matching with the window optimization
python demo.py --all-examples   # all three, one after another
python demo.py --text ababa --pattern aba --mode exact
python demo.py --text XYXYX --pattern ABA --mode parameterized --window
```

**Tests** (240 tests, about one minute):

```bash
python -m unittest discover -s tests -t .
python -m unittest tests.test_default_mode      # a single test module
```

**Benchmarks.** The folder `benchmarks/results/` holds the reviewed results of the standard
profile. Running the benchmarks *without* `--out` would overwrite them, so always pass `--out`:

```bash
python benchmarks/run.py --profile quick --out quick_results        # about 20 seconds
python benchmarks/check_results.py --dir quick_results
python benchmarks/run.py --profile standard --out standard_results  # about 10 minutes
python benchmarks/check_results.py --dir standard_results
python benchmarks/check_results.py                                  # checks benchmarks/results/
```

Every benchmark run first verifies that all compared algorithms return identical occurrence lists
and failure tables, and stops with an error if they do not; only then does it time anything.
Each run writes `results.csv`, `results.json` and `report.md` into the output folder.
`check_results.py` confirms that all three files exist, are complete, agree with each other and
that the numbers quoted in the report text can be recomputed from the CSV.

## Sample input and output

**Positions are 0-based.** A reported position `s` means the pattern matches `text[s : s + m]`
(Python slicing). In the text `ababa`, the pattern `aba` occurs at positions 0 and 2. The paper
counts from 1, so add 1 to compare with the paper's notation. Occurrences may overlap.

Exact matching:

<!-- output-of: python demo.py --text ababa --pattern aba --mode exact -->
```text
================================================================
Text    : 'ababa'  (length 5)
Pattern : 'aba'  (length 3)
Mode    : exact matching
Algorithm: KMP (failure function + automaton), checked against naive search
----------------------------------------------------------------
  Failure table (fail[i] = longest proper border of pattern[1..i]):
    index : 0 1 2 3
    value : 0 0 0 1
----------------------------------------------------------------
Matching positions (0-based): [0, 2]
Number of matches           : 2

ababa
^ ^
Cross-check against naive search: agree
================================================================
```

Parameterized matching (the paper's pattern `ABABCCBA`; `python demo.py --example 2`, the
explanatory heading lines of the example are omitted here):

<!-- output-of: python demo.py --example 2 -->
```text
================================================================
Text    : 'XYXYZZYXQRQRSSRQ'  (length 16)
Pattern : 'ABABCCBA'  (length 8)
Mode    : parameterized matching (p-matching)
Algorithm: parameterized KMP, default path (use_window=False)
----------------------------------------------------------------
  Table A (A[i] = last earlier position with the same symbol, or i if the symbol is new):
    index : 1 2 3 4 5 6 7 8
    value : 1 2 1 2 5 5 4 3
  Failure table (fail[i] = longest proper prefix of pattern[1..i] that p-matches its suffix):
    index : 0 1 2 3 4 5 6 7 8
    value : 0 0 1 2 3 2 1 2 2
  Search cost, selected (no window): 23 symbol comparisons, 0 window operations
  Search cost, other    (window): 12 symbol comparisons, 36 window operations
----------------------------------------------------------------
Matching positions (0-based): [0, 8]
Number of matches           : 2

XYXYZZYXQRQRSSRQ
^       ^
  at 0: 'XYXYZZYX'  via A->X, B->Y, C->Z
  at 8: 'QRQRSSRQ'  via A->Q, B->R, C->S
Cross-check against naive search and the other window setting: agree
================================================================
```

Using the package directly (the same values appear in the demo above):

<!-- python-session -->
```python
>>> from patmatch import kmp_search, kmp_param_search, kmp_param_failure, build_A_fast
>>> kmp_search("aba", "ababa")                              # exact, overlapping occurrences
[0, 2]
>>> kmp_param_search("ABABCCBA", "XYXYZZYXQRQRSSRQ")        # default mode
[0, 8]
>>> kmp_param_search("ABABCCBA", "XYXYZZYXQRQRSSRQ", use_window=True)   # window mode
[0, 8]
>>> build_A_fast("ABABCCBA")                                # Table A
[1, 2, 1, 2, 5, 5, 4, 3]
>>> kmp_param_failure("ABABCCBA")                           # parameterized failure table
[0, 0, 1, 2, 3, 2, 1, 2, 2]
```

## Core concepts

A longer, step-by-step treatment with worked traces is in
[docs/ALGORITHM_EXPLANATION.md](docs/ALGORITHM_EXPLANATION.md). In short:

**Parameterized matching.** Two strings of equal length *p-match* (written `S1 ~ S2`) when a
bijection between their symbols turns one into the other. `ABABCCBA ~ XYXYZZYX` through
`A->X, B->Y, C->Z`. Plain equality cannot decide this: `ABA` and `XYX` p-match although `A != X`,
while `XYX` and `XXY` do not p-match although both use two symbols.

**Table A.** For a pattern `P` with 1-based positions, `A[i]` is the largest `k < i` with
`P[k] = P[i]`, or `i` itself if the symbol has not appeared before. For `ABABCCBA` the table is
`[1, 2, 1, 2, 5, 5, 4, 3]`. `A[i] != i` means "this symbol repeats an earlier one";
`A[i] = i` means "this symbol is new". In the code the list is 0-indexed (entry `i` of the paper is
`table[i-1]`), but its *values* are the paper's 1-based positions.

**Compare.** `Compare(i, j)` decides whether pattern position `i` p-matches text position `j`,
*assuming the previous `i-1` pattern symbols already p-match the previous `i-1` window symbols*.
If `A[i] != i`, the text symbol must equal the text symbol aligned with `P[A[i]]` (one comparison).
If `A[i] = i`, the text symbol must differ from every earlier symbol of the window (a scan of up
to `i-1` symbols, or one dictionary lookup in window mode).

**Failure table.** `fail[i]` is the largest `l < i` such that the prefix `P[1..l]` p-matches the
suffix `P[i-l+1..i]` (0 if none). It is computed by the KMP failure loop with Compare in place of
equality and is used by the search to fall back without re-reading text. For `ABABCCBA` it is
`[0, 0, 1, 2, 3, 2, 1, 2, 2]` (index 0 is a placeholder). Unlike ordinary KMP, `fail[i] >= 1` for
every `i >= 2`, because any single symbol p-matches any other single symbol.

## Reference, default and window modes

These are the three parameterized KMP implementations. They return identical results; they differ
in which code runs. Benchmarks and documentation use these three names consistently.

| | **reference** | **default** | **window** |
|---|---|---|---|
| Call | `kmp_param_search_straightforward(...)` | `kmp_param_search(...)` (`use_window=False`) | `kmp_param_search(..., use_window=True)` |
| Table A when not supplied | `build_A` (O(m²) worst case) | `build_A_fast` (expected O(m)) | `build_A_fast` |
| New-symbol Compare | scans the window | scans the window | one dictionary lookup in a `SlidingWindow` |
| Symbols must be | comparable with `==` | comparable with `==` (an unhashable symbol makes `build_A_fast` fall back to `build_A`) | **hashable** (`TypeError` otherwise) |
| Purpose | independent reference for cross-checking | the recommended general-purpose mode | opt-in optimization, helpful when scans are long |

`use_window` is a keyword-only argument and defaults to `False`. The default was chosen from the
benchmark results: the window path was slower than the default in 29 of 36 search-phase
inputs and in 28 of 36 end-to-end inputs of the standard run, and clearly faster only where the
pattern has all-distinct symbols and is long enough for scans to dominate.

## Complexity summary

*n* is the text length, *m* the pattern length. Full table, derivations and the distinction between
theory and measurement are in [docs/COMPLEXITY.md](docs/COMPLEXITY.md).

| Algorithm | Preprocessing | Search | Guarantee |
|---|---|---|---|
| `naive_exact` | none | O(n·m) | worst case |
| `kmp_search` (exact) | O(m) | O(n), at most 2n comparisons | worst case |
| `naive_param` | none | O(n·m) plus dictionary cost | worst case |
| reference KMP | table A O(m²); failure O(m) Compare calls | at most 2n Compare calls; O(n·m) symbol comparisons | worst case |
| default KMP | table A expected O(m); failure as reference | same as reference | search: worst case; table A: expected (hashing) |
| window KMP | table A expected O(m); failure expected O(m) | at most 2n Compare calls and 4n window operations, expected O(n) | **expected** only (hashing); no worst-case bound claimed |

The paper's own parameterized KMP bound, O(n log σ) with a balanced search tree (deterministic),
is **not** reproduced by this implementation.

## Benchmark findings

Source: `benchmarks/results/report.md` (standard profile, 656 measurements; 58 inputs verified
before any timing). Everything below is observed on one machine and describes this Python code only.

**Environment of the reported run:** CPython 3.13.18, Linux 6.18.44 (x86_64), Intel Xeon
processor @ 2.10 GHz, 2 logical CPUs (virtualized), `PYTHONHASHSEED=0`, timer `time.perf_counter`,
garbage collector disabled while timing, median of at least 3 repeated samples, run on
2026-12-05, total runtime 583.5 s. Inputs: six synthetic shapes (all-equal, all-distinct with periodic
or random text, periodic, random over 4 symbols, random over 26 symbols), text lengths n = 10,000
and 100,000, pattern lengths m = 8, 64, 256; fixed seeds.

Findings:

* **Default versus window.** Search phase (tables supplied), 36 inputs: the window path was
  faster in 7, within ±10% in 0, slower in 29. End-to-end: faster in 7, within ±10% in 1, slower in
  28. Competitive end-to-end (fastest of the three or within 10% of it): default 26 of 36, reference
  24 of 36, window 7 of 36. By the rule the report applies, the default is the recommended
  general-purpose mode.
* **Where the window helps.** The 7 inputs in which it was clearly faster all use an all-distinct
  pattern, for example `all-distinct/periodic-text`, n = 100,000, m = 256: 2.39 s (default) versus
  130.91 ms (window), a ratio of 18.25×. In the same run the default's end-to-end time grew from
  529.14 ms (m = 64) to 2.39 s (m = 256), while the window path stayed near 130 ms.
* **Where the window hurts.** Repeated-symbol patterns take Compare's cheap one-comparison branch,
  which the window does not speed up, yet the window is still maintained at every step. For
  `all-equal`, n = 100,000, m = 64 the search-phase ratio default ÷ window was 0.25× (the window path was
  about four times slower).
* **Table A.** `build_A_fast` versus `build_A` on their own: from 0.78× (the unhashable-symbol
  fallback, m = 100) up to 6424× (all-distinct, m = 10,000: 7.43 s versus 1.16 ms). This is why the
  default builds table A with `build_A_fast`.
* **Reference versus default.** With tables supplied they run the same loop; the observed spread
  (0.65× to 1.84×, median 1.01×) is measurement noise.
* **Exact matching.** KMP's search was clearly faster than the naive search in 35 of 36 inputs
  (for example `all-equal`, n = 100,000, m = 256: 25,534,720 naive comparisons versus 100,000
  for KMP). The other input fell within ±10%.
* **`naive_param`** was clearly slower than the default KMP search in 28 of 36 inputs.

Limitations of these findings: one machine, one Python build and a virtualized CPU, so absolute
times are not portable and run-to-run noise exists; six synthetic shapes at a few sizes (no natural
text or images); large parameterized inputs were verified by sampling rather than exhaustively;
the ±10% band is a heuristic, not a statistical test. The paper's experiments used C++, other
inputs and other hardware, so these results neither confirm nor contradict them.

## Known limitations

* **Hashability.** Window mode (`use_window=True`) stores symbols in a dictionary, so symbols must
  be hashable; unhashable symbols (lists, dicts, sets) raise `TypeError`. `build_A_fast` handles
  unhashable symbols by silently falling back to the O(m²) `build_A`. The default and reference
  modes need only `==` and accept unhashable symbols.
* **NaN.** Dictionaries find a float NaN by object identity, while `nan == nan` is false. If the
  *same* NaN object occurs twice, `build_A_fast` therefore counts it as a repeated symbol, but
  `build_A` (which uses `==`) does not, and the two tables differ. The model assumes ordinary
  symbols with reflexive equality; this case is documented, not handled.
* **No worst-case guarantee for hashing paths.** `build_A_fast` and window mode are *expected*
  linear because dictionary operations are O(1) on average; a pathological collision pattern could
  make single operations slow. The default and reference search loops have the worst-case O(n·m) bound.
* **Compare's precondition.** `compare` is an incremental test and is only correct when the
  preceding symbols already p-match; it is not a general symbol-equality test. The KMP loops
  guarantee the precondition; `compare` raises `ValueError` for out-of-range arguments and for a
  window in the wrong position, but cannot detect a violated precondition itself.
* **Inputs.** Patterns and texts are indexable sequences (for example `str`, `list`, `tuple`). The
  empty pattern is rejected; an empty text simply has no matches. Only the single-alphabet model
  (every symbol is a parameter) is implemented.
* **Counters.** `Stats` does not record the table-A construction that the KMP functions perform
  internally when `A` is not passed.
* **Scope.** This is a teaching-oriented Python implementation; its timings do not reproduce the
  paper's C++ experiments, and it makes no claim to the paper's O(n log σ) bound.

## Further documentation

* [docs/ALGORITHM_EXPLANATION.md](docs/ALGORITHM_EXPLANATION.md): the algorithms step by step, with worked examples.
* [docs/COMPLEXITY.md](docs/COMPLEXITY.md): complexity table; theory versus measurement.
* [docs/TESTING.md](docs/TESTING.md): running the tests, what they cover, benchmark verification.
* `benchmarks/results/report.md`: the full benchmark report with all tables.
