# Complexity: Theory versus Measurement

This document separates two different kinds of statements:

* **Theoretical bounds**: what the algorithm guarantees (or, where stated, *expects*) as the input grows.
  They come from the structure of the code and from the docstrings in `patmatch/`.
* **Measured runtimes**: what was observed in Python on one machine
  (`benchmarks/results/report.md`). They depend on the interpreter, the hardware, the input shapes and the
  sizes tested, and they do not prove or disprove a bound.

**This implementation does not reproduce the paper's C++ experimental results,** and it does not
implement the paper's O(n log σ) deterministic bound for parameterized KMP (which uses a balanced search
tree). Nothing below should be read as a statement about the paper's experiments.

Notation: *n* = text length, *m* = pattern length, σ = number of distinct symbols. "Compare call" means one
call of the Compare operation (see [ALGORITHM_EXPLANATION.md](ALGORITHM_EXPLANATION.md)).

## 1. Complexity table

| Implementation | Preprocessing | Search | Extra space | Kind of guarantee | Symbol requirement |
|---|---|---|---|---|---|
| `naive_exact` | none | O(n·m) | O(1) | worst case | `==` |
| `kmp_failure` + `kmp_search` | O(m); at most 2(m−1) comparisons | O(n); at most 2n comparisons | O(m) | worst case | `==` |
| `naive_param` | none | O(n·m) plus dictionary cost | O(min(m, σ)) | worst case (dictionary operations are expected O(1)) | hashable |
| `build_A` (straightforward) | table A: O(m²) | n/a | O(m) | worst case | `==` |
| `build_A_fast` | table A: expected O(m), 2m dictionary operations | n/a | O(m) | **expected** (hashing); falls back to the O(m²) `build_A` for unhashable symbols | hashable (else fallback) |
| **reference** parameterized KMP (`*_straightforward`) | table A O(m²); failure function: O(m) Compare calls, O(m²) symbol comparisons worst case | at most 2n Compare calls; **O(n·m)** symbol comparisons worst case | O(m) | worst case | `==` |
| **default** parameterized KMP (`use_window=False`) | table A expected O(m) (`build_A_fast`); failure function as in reference | as reference: at most 2n Compare calls, O(n·m) symbol comparisons worst case | O(m) | search and failure: worst case; table A: expected | `==` (unhashable symbols make table A fall back to O(m²)) |
| **window** parameterized KMP (`use_window=True`) | table A expected O(m); failure function: O(m) Compare calls and expected O(m) dictionary operations | at most 2n Compare calls and at most 4n window dictionary operations: **expected O(n)** | O(m) (the window holds at most m symbols) | **expected** only; no deterministic worst-case bound is claimed | hashable (`TypeError` otherwise) |
| the paper's parameterized KMP | n/a | O(n log σ) with a balanced tree | n/a | deterministic | order on symbols; **not implemented here** |

"Expected" means: Python's `dict` is a hash table whose operations are O(1) on average, assuming the symbols
hash well and hashing one symbol is O(1). A pathological collision pattern could make a single operation as
slow as the table size, so no worst-case claim is made for `build_A_fast` or for window mode.

## 2. Where the bounds come from

**Exact KMP.** The state `k` rises by at most 1 per text symbol and every fall-back strictly lowers it, so there
are at most `n` fall-backs and at most `2n` comparisons; the failure function is built by the same argument
over the pattern, with at most `2(m−1)` comparisons.

**Parameterized KMP, number of Compare calls.** The same amortization applies, because the loops are the KMP loops
with Compare as the test: at most `2n` Compare calls in the search and `O(m)` in the failure function.

**Parameterized KMP, cost of one Compare call.** In the repeat case (`A[i] ≠ i`) it is one comparison. In the
new-symbol case (`A[i] = i`) the straightforward Compare scans up to `i−1` window symbols, so one call can
cost O(m). Multiplying gives the O(n·m) worst-case bound for the reference and default searches; it is an
upper bound derived this way, and the benchmark inputs `all-distinct` patterns against periodic text are the
kind of input on which scans are long. The failure function has O(m) Compare calls of O(m) each, so O(m²).

**Window mode.** The window replaces the scan by one dictionary lookup. Each text symbol is pushed at most
once and popped at most once, and at most `2n` lookups happen (one per Compare call), so a search performs at
most `n + n + 2n = 4n` dictionary operations. With expected O(1) per dictionary operation this gives expected
O(n). The unit tests check the operation counts (`Stats.window_ops`) against these bounds.

**Table A.** `build_A` walks backwards for every position: with all symbols distinct, position `i` performs
`i−1` comparisons, `m(m−1)/2` in total (for m = 10,000 the benchmark counted 49,995,000). `build_A_fast` does
two dictionary operations per position (`2m`; for m = 10,000 the benchmark counted 20,000).

## 3. Measured runtimes (what the benchmark observed)

Source: `benchmarks/results/report.md`, standard profile, 2026-12-05. CPython 3.13.18 on Linux x86_64, Intel
Xeon processor @ 2.10 GHz, 2 logical CPUs (virtualized); medians of at least 3 samples; garbage collector
disabled while timing; every input verified before timing. Six synthetic input shapes, n ∈ {10,000, 100,000},
m ∈ {8, 64, 256} (and m up to 10,000 for the stand-alone table benchmark).

**Counters are deterministic; times are not.** The operation counters are exactly reproducible; the times vary
from run to run and from machine to machine.

| Observation (this run only) | Measured | Relation to theory |
|---|---|---|
| Exact matching, `all-equal`, n = 100,000, m = 256 | naive: 25,534,720 comparisons, 2.42 s; KMP: 100,000 comparisons, 29.06 ms | consistent with O(n·m) versus O(n) |
| Exact matching, `random-26`, n = 100,000, m = 8 | naive 103,998 comparisons; KMP 103,847 | on random text the naive algorithm is also near-linear, as its docstring notes |
| Table A, all-distinct, m = 10,000 | `build_A`: 49,995,000 comparisons, 7.43 s; `build_A_fast`: 20,000 dictionary operations, 1.16 ms | consistent with O(m²) versus O(m) |
| Default end-to-end, `all-distinct/periodic-text`, n = 100,000 | 170.29 ms (m = 8), 529.14 ms (m = 64), 2.39 s (m = 256) | grows roughly in proportion to m on this input, as the O(n·m) bound allows |
| Window end-to-end, same input | 116.56 ms (m = 8), 128.83 ms (m = 64), 130.91 ms (m = 256) | nearly flat in m, as expected O(n) suggests |
| Window, `all-equal`, n = 100,000, m = 64, search phase | 99,999 comparisons and 199,938 window operations, against 99,999 comparisons for the default | the window adds work where there is nothing to replace |
| Default versus window, search phase, 36 inputs | window faster in 7, within ±10% in 0, slower in 29 | a better *asymptotic* bound for window mode did not mean faster in most inputs |

**Why the measurements can disagree with the bounds.** A bound describes how cost grows for the worst input;
it ignores constant factors. In CPython one dictionary operation plus its method call costs more than one
iteration of a simple scan loop, so for short scans (small m, repeated symbols, random text) the window
mode's bookkeeping costs more than the scan it replaces. The bound `O(n)` for window mode and `O(n·m)` for the
default only separate once scans are long enough, which in these benchmarks happened for all-distinct patterns
with m = 64 and above (and, at n = 100,000, with m = 8 against periodic text).

**What the measurements do not show.** They do not show that the window mode is faster in general, nor that
the default is faster in general: the winner depends on the pattern shape and the sizes. They cover six
synthetic shapes at a few sizes; they do not cover natural text or images; large parameterized inputs were verified by sampling rather than
exhaustively; and the ±10% "no clear difference" band the report uses is a heuristic, not a statistical test.
The reference-versus-default search times, which run identical loops, differ by 0.65× to 1.84× (median
1.01×), which gives an idea of the run-to-run noise.

## 4. Summary

* Use the table in section 1 for **what the algorithms guarantee** (worst case or expected), and
  `report.md` for **what was observed**.
* The recommended general-purpose mode, from the measurements (default competitive in 26 of 36 end-to-end
  inputs, window in 7 of 36), is the **default**; window mode is an explicit opt-in for long, mostly
  distinct patterns.
* None of these results reproduces, confirms or contradicts the paper's C++ experiments.
