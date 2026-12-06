# Benchmark report: pattern matching in Python

> **These are Python timings of this project's own code, on one machine. They do NOT reproduce the experiments of the paper (which used C++, other inputs and other hardware), and no conclusion about the paper's results should be drawn from them.** Timings are machine- and run-dependent; the operation counters (comparisons, dictionary operations) are deterministic.

## Environment

| item | value |
|---|---|
| timestamp_utc | 2026-12-05T09:34:08+00:00 |
| python_version | 3.13.18 (main, Oct 26 2026, 14:08:19) [Clang 23.1.3 ] |
| python_implementation | CPython |
| os | Linux-6.18.44-fc-v1252-x86_64-with-glibc2.39 |
| machine | x86_64 |
| cpu_model | Intel(R) Xeon(R) Processor @ 2.10GHz |
| cpu_count | 2 |
| load_average_at_start | [0.0732421875, 0.01611328125, 0.0048828125] |
| load_average_at_end | [1.0, 0.87744140625, 0.49365234375] |
| PYTHONHASHSEED | 0 |
| hash_randomization_flag | 0 |
| optimize_flag | 0 |
| timer | time.perf_counter |
| timer_resolution_s | 1e-09 |
| gc_during_timing | disabled (re-enabled between measurements) |
| total_runtime_s | 583.5 |

Configuration: profile `standard`, text lengths n = [10000, 100000], pattern lengths m = [8, 64, 256], base seed 20261204 (each input derives its seed from its shape, n and m), timing = {'min_repeats': 3, 'max_repeats': 15, 'budget': 2.0, 'cap': 30.0}.

## Method

- **Verify, then time.** Every input was checked *before any timing*: all compared algorithms returned identical occurrence lists, table A matched an independent `str.rfind` oracle, failure tables matched each other (and the brute-force definition for m ≤ 64), and exact matching matched `str.find`. Parameterized results were compared with the canonical-numbering oracle when n·m ≤ 3,000,000; for larger inputs 300 reported occurrences were re-checked as true bijections and 200 random non-reported positions were checked to be non-matches (a sample, not a proof).
  Inputs verified: 58; any mismatch would have aborted the run.
- **Three parameterized KMP implementations, never to be confused.** **reference** = `kmp_param_failure_straightforward` / `kmp_param_search_straightforward` (window-free, table A from the O(m²) `build_A`; kept as the independent reference). **default** = the public `kmp_param_failure` / `kmp_param_search` called with `use_window=False` (the default); table A is **omitted** in the end-to-end call, so the function builds it with `build_A_fast`; no sliding window. **window** = the same public functions with the explicit opt-in `use_window=True` (sliding window, table A from `build_A_fast`). All three, plus `naive_param`, were verified against each other before timing, including the failure tables.
- **Preprocessing, search and end-to-end are separate measurements.** *preprocess:A* and *preprocess:failure* time table construction alone. *search* rows are given **precomputed** tables, so no table construction is inside a search-only time. *end-to-end* rows make one call that builds table A and the failure function itself and then searches (default and window: `A` and `fail` omitted). Naive algorithms have no preprocessing.
- **Median of repeated samples** (min/max are in the CSV). One warm-up call per operation; short operations are batched so each sample lasts ≥ 5 ms; garbage collection is disabled while timing. A call slower than the cap is measured once and marked ⚠.
- **Counters** come from a separate untimed run with `Stats`: `comparisons` = symbol equality comparisons; `window_ops` = dictionary operations of the sliding window; `table_ops` = dictionary operations of `build_A_fast`. The end-to-end rows have no counters because the KMP functions build table A internally without recording it. default and reference rows always have `window_ops` = 0.

## Theory (not measured) versus what is observed below

| algorithm | theoretical bound (from the algorithm / its docstring) |
|---|---|
| naive exact | O(n·m) worst case |
| KMP exact | O(m) preprocessing + O(n) search (≤ 2n comparisons) |
| naive parameterized (dictionaries) | O(n·m) worst case |
| reference parameterized KMP | ≤ 2n Compare calls, but a new-symbol Compare scans O(i) symbols ⇒ O(n·m) worst case; table A costs O(m²) worst case |
| default parameterized KMP (`use_window=False`, table by `build_A_fast`) | same loops and the same O(n·m) worst-case search as the reference; table A is **expected** O(m) with hashing (falls back to O(m²) for unhashable symbols); works for any symbols that support == |
| window parameterized KMP (`use_window=True`) | ≤ 2n Compare calls and ≤ 4n window dictionary operations ⇒ **expected** O(n + m) with hashing; no deterministic worst-case guarantee (hash collisions); needs hashable symbols |
| the paper's parameterized KMP | O(n log σ) with a balanced tree (deterministic); **not reproduced here** |

Observed timings can disagree with these bounds: bounds describe growth for the worst input, not constant factors or typical inputs, and Python's interpreter overhead per operation differs between a loop, a dictionary operation and a scan.

## 1. Exact matching: naive vs KMP

| shape | n | m | occurrences | naive search | KMP search | KMP failure (preproc.) | naive ÷ KMP | naive comparisons | KMP comparisons |
|---|---|---|---|---|---|---|---|---|---|
| all-equal | 10,000 | 8 | 9,993 | 7.04 ms | 1.32 ms | 0.9 µs | 5.32× | 79,944 | 10,000 |
| all-equal | 10,000 | 64 | 9,937 | 56.13 ms | 2.53 ms | 10.8 µs | 22.18× | 635,968 | 10,000 |
| all-equal | 10,000 | 256 | 9,745 | 269.90 ms | 2.32 ms | 41.7 µs | 116.47× | 2,494,720 | 10,000 |
| all-equal | 100,000 | 8 | 99,993 | 84.30 ms | 15.14 ms | 0.9 µs | 5.57× | 799,944 | 100,000 |
| all-equal | 100,000 | 64 | 99,937 | 761.33 ms | 14.55 ms | 6.2 µs | 52.34× | 6,395,968 | 100,000 |
| all-equal | 100,000 | 256 | 99,745 | 2.42 s | 29.06 ms | 25.4 µs | 83.36× | 25,534,720 | 100,000 |
| all-distinct/periodic-text | 10,000 | 8 | 1,250 | 2.29 ms | 999.4 µs | 1.0 µs | 2.29× | 18,743 | 10,000 |
| all-distinct/periodic-text | 10,000 | 64 | 156 | 2.29 ms | 930.6 µs | 6.4 µs | 2.46× | 19,765 | 10,000 |
| all-distinct/periodic-text | 10,000 | 256 | 39 | 2.22 ms | 912.9 µs | 24.2 µs | 2.43× | 19,690 | 10,000 |
| all-distinct/periodic-text | 100,000 | 8 | 12,500 | 40.72 ms | 10.17 ms | 0.9 µs | 4.00× | 187,493 | 100,000 |
| all-distinct/periodic-text | 100,000 | 64 | 1,562 | 23.29 ms | 9.29 ms | 6.3 µs | 2.51× | 198,343 | 100,000 |
| all-distinct/periodic-text | 100,000 | 256 | 390 | 23.51 ms | 9.11 ms | 24.1 µs | 2.58× | 199,195 | 100,000 |
| all-distinct/random-text | 10,000 | 8 | 0 | 1.55 ms | 1.03 ms | 1.0 µs | 1.51× | 10,691 | 10,661 |
| all-distinct/random-text | 10,000 | 64 | 0 | 2.70 ms | 1.52 ms | 10.2 µs | 1.77× | 10,022 | 10,085 |
| all-distinct/random-text | 10,000 | 256 | 0 | 2.52 ms | 1.64 ms | 41.2 µs | 1.54× | 9,764 | 10,020 |
| all-distinct/random-text | 100,000 | 8 | 0 | 15.19 ms | 9.87 ms | 0.9 µs | 1.54× | 106,617 | 106,231 |
| all-distinct/random-text | 100,000 | 64 | 0 | 14.46 ms | 10.28 ms | 6.4 µs | 1.41× | 100,750 | 100,808 |
| all-distinct/random-text | 100,000 | 256 | 0 | 26.48 ms | 15.74 ms | 39.0 µs | 1.68× | 99,955 | 100,211 |
| periodic | 10,000 | 8 | 3,331 | 3.55 ms | 1.18 ms | 0.9 µs | 3.01× | 33,310 | 10,000 |
| periodic | 10,000 | 64 | 3,313 | 18.50 ms | 1.17 ms | 6.1 µs | 15.75× | 218,656 | 10,000 |
| periodic | 10,000 | 256 | 3,249 | 68.94 ms | 1.59 ms | 26.9 µs | 43.30× | 838,240 | 10,000 |
| periodic | 100,000 | 8 | 33,331 | 52.46 ms | 11.77 ms | 0.9 µs | 4.46× | 333,310 | 100,000 |
| periodic | 100,000 | 64 | 33,313 | 302.42 ms | 13.00 ms | 6.5 µs | 23.27× | 2,198,656 | 100,000 |
| periodic | 100,000 | 256 | 33,249 | 922.13 ms | 20.44 ms | 40.1 µs | 45.11× | 8,578,240 | 100,000 |
| random-4 | 10,000 | 8 | 0 | 2.22 ms | 1.26 ms | 0.9 µs | 1.76× | 13,354 | 12,518 |
| random-4 | 10,000 | 64 | 0 | 1.80 ms | 1.16 ms | 7.4 µs | 1.55× | 13,209 | 12,464 |
| random-4 | 10,000 | 256 | 0 | 1.78 ms | 1.19 ms | 30.1 µs | 1.51× | 13,081 | 12,563 |
| random-4 | 100,000 | 8 | 1 | 19.68 ms | 12.07 ms | 1.0 µs | 1.63× | 133,318 | 124,541 |
| random-4 | 100,000 | 64 | 0 | 19.33 ms | 20.31 ms | 7.6 µs | 0.95× | 133,234 | 124,689 |
| random-4 | 100,000 | 256 | 0 | 19.53 ms | 11.59 ms | 29.2 µs | 1.69× | 132,623 | 123,220 |
| random-26 | 10,000 | 8 | 0 | 2.62 ms | 1.63 ms | 1.5 µs | 1.61× | 10,374 | 10,374 |
| random-26 | 10,000 | 64 | 0 | 1.47 ms | 970.3 µs | 6.4 µs | 1.51× | 10,334 | 10,392 |
| random-26 | 10,000 | 256 | 0 | 1.42 ms | 975.2 µs | 24.8 µs | 1.45× | 10,148 | 10,386 |
| random-26 | 100,000 | 8 | 0 | 15.01 ms | 9.73 ms | 0.9 µs | 1.54× | 103,998 | 103,847 |
| random-26 | 100,000 | 64 | 0 | 15.45 ms | 10.20 ms | 6.6 µs | 1.51× | 104,043 | 103,946 |
| random-26 | 100,000 | 256 | 0 | 15.70 ms | 10.82 ms | 25.7 µs | 1.45× | 103,705 | 103,838 |

`naive ÷ KMP` > 1 means KMP's search was faster. Compare the *comparison counts* (machine-independent) with the times.

In 13 inputs the two algorithms perform nearly the same number of comparisons (within 5%), yet naive is more than 1.25× slower (up to 1.77×). That gap is a constant-factor effect of these Python implementations (the cost of one loop iteration and of restarting the inner loop at every alignment differ), not an algorithmic difference; it was not investigated further.

## 2. Parameterized matching: search phase only (tables supplied; no table construction timed)

| shape | n | m | occurrences | naive_param | reference | default | window | reference ÷ default | default ÷ window | verdict (±10%) | default comparisons | window comparisons | window ops |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all-equal | 10,000 | 8 | 9,993 | 14.70 ms | 3.33 ms | 3.40 ms | 11.84 ms | 0.98× | 0.29× | window SLOWER | 9,999 | 9,999 | 19,994 |
| all-equal | 10,000 | 64 | 9,937 | 135.74 ms | 3.50 ms | 3.35 ms | 11.63 ms | 1.04× | 0.29× | window SLOWER | 9,999 | 9,999 | 19,938 |
| all-equal | 10,000 | 256 | 9,745 | 545.77 ms | 6.12 ms | 6.14 ms | 20.93 ms | 1.00× | 0.29× | window SLOWER | 9,999 | 9,999 | 19,746 |
| all-equal | 100,000 | 8 | 99,993 | 154.68 ms | 36.07 ms | 39.35 ms | 128.30 ms | 0.92× | 0.31× | window SLOWER | 99,999 | 99,999 | 199,994 |
| all-equal | 100,000 | 64 | 99,937 | 1.09 s | 35.30 ms | 34.46 ms | 135.88 ms | 1.02× | 0.25× | window SLOWER | 99,999 | 99,999 | 199,938 |
| all-equal | 100,000 | 256 | 99,745 | 4.94 s | 63.00 ms | 35.55 ms | 113.66 ms | 1.77× | 0.31× | window SLOWER | 99,999 | 99,999 | 199,746 |
| all-distinct/periodic-text | 10,000 | 8 | 9,993 | 16.70 ms | 9.25 ms | 8.92 ms | 11.32 ms | 1.04× | 0.79× | window SLOWER | 69,972 | 0 | 29,993 |
| all-distinct/periodic-text | 10,000 | 64 | 9,937 | 148.56 ms | 58.06 ms | 51.37 ms | 11.32 ms | 1.13× | 4.54× | window faster | 627,984 | 0 | 29,937 |
| all-distinct/periodic-text | 10,000 | 256 | 9,745 | 656.16 ms | 196.96 ms | 261.23 ms | 11.38 ms | 0.75× | 22.95× | window faster | 2,517,360 | 0 | 29,745 |
| all-distinct/periodic-text | 100,000 | 8 | 99,993 | 191.49 ms | 102.90 ms | 92.53 ms | 117.90 ms | 1.11× | 0.78× | window SLOWER | 699,972 | 0 | 299,993 |
| all-distinct/periodic-text | 100,000 | 64 | 99,937 | 1.37 s | 568.03 ms | 593.71 ms | 141.76 ms | 0.96× | 4.19× | window faster | 6,297,984 | 0 | 299,937 |
| all-distinct/periodic-text | 100,000 | 256 | 99,745 | 6.69 s | 2.06 s | 2.30 s | 125.65 ms | 0.90× | 18.27× | window faster | 25,467,360 | 0 | 299,745 |
| all-distinct/random-text | 10,000 | 8 | 1,212 | 11.97 ms | 18.28 ms | 10.08 ms | 15.36 ms | 1.81× | 0.66× | window SLOWER | 59,054 | 0 | 38,776 |
| all-distinct/random-text | 10,000 | 64 | 0 | 54.89 ms | 37.55 ms | 21.38 ms | 24.11 ms | 1.76× | 0.89× | window SLOWER | 202,716 | 0 | 39,982 |
| all-distinct/random-text | 10,000 | 256 | 0 | 64.46 ms | 71.21 ms | 38.65 ms | 14.67 ms | 1.84× | 2.63× | window faster | 432,418 | 0 | 39,932 |
| all-distinct/random-text | 100,000 | 8 | 11,834 | 117.60 ms | 111.45 ms | 160.28 ms | 178.74 ms | 0.70× | 0.90× | window SLOWER | 586,228 | 0 | 388,158 |
| all-distinct/random-text | 100,000 | 64 | 0 | 326.09 ms | 341.54 ms | 372.34 ms | 206.03 ms | 0.92× | 1.81× | window faster | 2,036,938 | 0 | 399,954 |
| all-distinct/random-text | 100,000 | 256 | 0 | 872.53 ms | 383.42 ms | 442.16 ms | 149.01 ms | 0.87× | 2.97× | window faster | 4,173,673 | 0 | 399,946 |
| periodic | 10,000 | 8 | 9,993 | 14.49 ms | 6.40 ms | 3.48 ms | 11.14 ms | 1.84× | 0.31× | window SLOWER | 10,000 | 9,997 | 19,996 |
| periodic | 10,000 | 64 | 9,937 | 104.35 ms | 3.41 ms | 3.38 ms | 11.23 ms | 1.01× | 0.30× | window SLOWER | 10,000 | 9,997 | 19,940 |
| periodic | 10,000 | 256 | 9,745 | 540.80 ms | 4.00 ms | 3.74 ms | 10.98 ms | 1.07× | 0.34× | window SLOWER | 10,000 | 9,997 | 19,748 |
| periodic | 100,000 | 8 | 99,993 | 160.90 ms | 36.82 ms | 40.99 ms | 120.28 ms | 0.90× | 0.34× | window SLOWER | 100,000 | 99,997 | 199,996 |
| periodic | 100,000 | 64 | 99,937 | 1.14 s | 39.68 ms | 38.53 ms | 114.13 ms | 1.03× | 0.34× | window SLOWER | 100,000 | 99,997 | 199,940 |
| periodic | 100,000 | 256 | 99,745 | 4.69 s | 36.40 ms | 55.67 ms | 182.72 ms | 0.65× | 0.30× | window SLOWER | 100,000 | 99,997 | 199,748 |
| random-4 | 10,000 | 8 | 8 | 8.11 ms | 7.59 ms | 8.56 ms | 16.98 ms | 0.89× | 0.50× | window SLOWER | 26,117 | 1,304 | 38,237 |
| random-4 | 10,000 | 64 | 0 | 5.89 ms | 6.33 ms | 6.30 ms | 14.96 ms | 1.01× | 0.42× | window SLOWER | 20,316 | 6,576 | 32,178 |
| random-4 | 10,000 | 256 | 0 | 6.17 ms | 6.64 ms | 7.39 ms | 16.07 ms | 0.90× | 0.46× | window SLOWER | 22,012 | 4,976 | 33,822 |
| random-4 | 100,000 | 8 | 46 | 65.06 ms | 67.16 ms | 66.96 ms | 167.08 ms | 1.00× | 0.40× | window SLOWER | 202,433 | 65,540 | 321,715 |
| random-4 | 100,000 | 64 | 0 | 118.19 ms | 101.28 ms | 61.23 ms | 154.28 ms | 1.65× | 0.40× | window SLOWER | 191,359 | 73,238 | 312,432 |
| random-4 | 100,000 | 256 | 0 | 50.20 ms | 56.68 ms | 65.34 ms | 141.87 ms | 0.87× | 0.46× | window SLOWER | 156,000 | 94,789 | 285,191 |
| random-26 | 10,000 | 8 | 3,193 | 23.53 ms | 10.19 ms | 9.93 ms | 14.60 ms | 1.03× | 0.68× | window SLOWER | 65,267 | 0 | 36,793 |
| random-26 | 10,000 | 64 | 0 | 10.21 ms | 8.47 ms | 8.40 ms | 14.57 ms | 1.01× | 0.58× | window SLOWER | 47,843 | 6,721 | 32,155 |
| random-26 | 10,000 | 256 | 0 | 13.05 ms | 10.35 ms | 10.03 ms | 14.92 ms | 1.03× | 0.67× | window SLOWER | 64,850 | 3,068 | 36,029 |
| random-26 | 100,000 | 8 | 72 | 101.83 ms | 95.23 ms | 85.14 ms | 228.00 ms | 1.12× | 0.37× | window SLOWER | 458,463 | 68,632 | 325,938 |
| random-26 | 100,000 | 64 | 0 | 135.24 ms | 174.64 ms | 105.42 ms | 154.20 ms | 1.66× | 0.68× | window SLOWER | 609,545 | 42,386 | 355,863 |
| random-26 | 100,000 | 256 | 0 | 154.68 ms | 135.18 ms | 154.97 ms | 196.03 ms | 0.87× | 0.79× | window SLOWER | 768,132 | 14,225 | 383,101 |

`default ÷ window` > 1 means the window search was faster; the verdict compares the window path with the **default**. `reference ÷ default` should be close to 1 here: with tables supplied the reference and the default run the same loop, so its spread shows the run-to-run noise on this machine. The ±10% band is a rule of thumb, not a statistical test.

## 3. Preprocessing: table A and failure function (largest n for each shape)

| shape | m | table A: reference (`build_A`) | table A: default (`build_A_fast`) | table A: window (`build_A_fast`) | A: reference ÷ default | failure: reference | failure: default | failure: window | failure: default ÷ window |
|---|---|---|---|---|---|---|---|---|---|
| all-equal | 8 | 1.5 µs | 1.0 µs | 1.7 µs | 1.54× | 2.1 µs | 2.1 µs | 7.1 µs | 0.30× |
| all-equal | 64 | 10.8 µs | 5.3 µs | 5.2 µs | 2.05× | 16.7 µs | 15.6 µs | 31.9 µs | 0.49× |
| all-equal | 256 | 84.7 µs | 20.0 µs | 23.5 µs | 4.23× | 106.3 µs | 61.8 µs | 136.8 µs | 0.45× |
| all-distinct/periodic-text | 8 | 3.1 µs | 0.9 µs | 2.0 µs | 3.54× | 3.5 µs | 3.6 µs | 8.5 µs | 0.42× |
| all-distinct/periodic-text | 64 | 210.0 µs | 6.0 µs | 6.4 µs | 34.97× | 195.1 µs | 153.8 µs | 38.5 µs | 4.00× |
| all-distinct/periodic-text | 256 | 2.70 ms | 37.6 µs | 24.5 µs | 71.93× | 2.33 ms | 3.36 ms | 179.1 µs | 18.76× |
| all-distinct/random-text | 8 | 3.3 µs | 0.9 µs | 0.9 µs | 3.69× | 3.5 µs | 3.6 µs | 4.6 µs | 0.77× |
| all-distinct/random-text | 64 | 155.6 µs | 5.9 µs | 7.0 µs | 26.32× | 142.3 µs | 148.2 µs | 60.7 µs | 2.44× |
| all-distinct/random-text | 256 | 2.53 ms | 24.2 µs | 23.3 µs | 104.59× | 2.18 ms | 2.23 ms | 151.2 µs | 14.75× |
| periodic | 8 | 2.4 µs | 0.9 µs | 1.0 µs | 2.57× | 2.3 µs | 2.6 µs | 4.9 µs | 0.54× |
| periodic | 64 | 21.0 µs | 5.6 µs | 5.5 µs | 3.75× | 16.2 µs | 16.5 µs | 40.4 µs | 0.41× |
| periodic | 256 | 87.6 µs | 38.8 µs | 40.0 µs | 2.26× | 67.8 µs | 76.1 µs | 226.5 µs | 0.34× |
| random-4 | 8 | 2.4 µs | 0.9 µs | 0.9 µs | 2.55× | 4.2 µs | 4.1 µs | 9.6 µs | 0.42× |
| random-4 | 64 | 44.4 µs | 6.0 µs | 6.1 µs | 7.40× | 53.7 µs | 34.4 µs | 81.6 µs | 0.42× |
| random-4 | 256 | 109.0 µs | 41.8 µs | 24.1 µs | 2.61× | 122.5 µs | 124.8 µs | 335.1 µs | 0.37× |
| random-26 | 8 | 2.6 µs | 0.9 µs | 0.9 µs | 2.89× | 4.8 µs | 4.8 µs | 8.9 µs | 0.54× |
| random-26 | 64 | 150.3 µs | 7.2 µs | 6.0 µs | 20.98× | 93.2 µs | 54.7 µs | 82.8 µs | 0.66× |
| random-26 | 256 | 496.1 µs | 23.1 µs | 24.3 µs | 21.51× | 266.8 µs | 258.7 µs | 368.4 µs | 0.70× |

The default and window rows for table A time the same function (`build_A_fast`); both are listed so that each implementation has a complete set of rows. Failure-function rows are given table A, so they exclude table construction.

## 4. End-to-end: one call that builds table A, the failure function and searches

| shape | n | m | naive_param (search only) | reference | default | window | reference ÷ default | default ÷ window | verdict (window vs default) |
|---|---|---|---|---|---|---|---|---|---|
| all-equal | 10,000 | 8 | 14.70 ms | 3.36 ms | 3.35 ms | 11.29 ms | 1.00× | 0.30× | window SLOWER |
| all-equal | 10,000 | 64 | 135.74 ms | 3.42 ms | 3.37 ms | 12.78 ms | 1.02× | 0.26× | window SLOWER |
| all-equal | 10,000 | 256 | 545.77 ms | 6.30 ms | 5.72 ms | 18.63 ms | 1.10× | 0.31× | window SLOWER |
| all-equal | 100,000 | 8 | 154.68 ms | 35.08 ms | 39.79 ms | 151.52 ms | 0.88× | 0.26× | window SLOWER |
| all-equal | 100,000 | 64 | 1.09 s | 33.79 ms | 36.86 ms | 131.06 ms | 0.92× | 0.28× | window SLOWER |
| all-equal | 100,000 | 256 | 4.94 s | 34.81 ms | 40.51 ms | 123.02 ms | 0.86× | 0.33× | window SLOWER |
| all-distinct/periodic-text | 10,000 | 8 | 16.70 ms | 9.06 ms | 8.66 ms | 11.17 ms | 1.05× | 0.77× | window SLOWER |
| all-distinct/periodic-text | 10,000 | 64 | 148.56 ms | 57.27 ms | 49.12 ms | 11.43 ms | 1.17× | 4.30× | window faster |
| all-distinct/periodic-text | 10,000 | 256 | 656.16 ms | 197.29 ms | 195.79 ms | 19.87 ms | 1.01× | 9.85× | window faster |
| all-distinct/periodic-text | 100,000 | 8 | 191.49 ms | 93.50 ms | 170.29 ms | 116.56 ms | 0.55× | 1.46× | window faster |
| all-distinct/periodic-text | 100,000 | 64 | 1.37 s | 640.67 ms | 529.14 ms | 128.83 ms | 1.21× | 4.11× | window faster |
| all-distinct/periodic-text | 100,000 | 256 | 6.69 s | 2.71 s | 2.39 s | 130.91 ms | 1.14× | 18.25× | window faster |
| all-distinct/random-text | 10,000 | 8 | 11.97 ms | 9.84 ms | 9.70 ms | 26.09 ms | 1.02× | 0.37× | window SLOWER |
| all-distinct/random-text | 10,000 | 64 | 54.89 ms | 20.55 ms | 21.59 ms | 24.25 ms | 0.95× | 0.89× | window SLOWER |
| all-distinct/random-text | 10,000 | 256 | 64.46 ms | 77.72 ms | 38.86 ms | 15.14 ms | 2.00× | 2.57× | window faster |
| all-distinct/random-text | 100,000 | 8 | 117.60 ms | 100.65 ms | 118.13 ms | 150.57 ms | 0.85× | 0.78× | window SLOWER |
| all-distinct/random-text | 100,000 | 64 | 326.09 ms | 214.42 ms | 216.12 ms | 227.90 ms | 0.99× | 0.95× | no clear difference |
| all-distinct/random-text | 100,000 | 256 | 872.53 ms | 408.22 ms | 391.98 ms | 151.89 ms | 1.04× | 2.58× | window faster |
| periodic | 10,000 | 8 | 14.49 ms | 6.28 ms | 3.34 ms | 11.34 ms | 1.88× | 0.29× | window SLOWER |
| periodic | 10,000 | 64 | 104.35 ms | 3.35 ms | 3.37 ms | 11.32 ms | 0.99× | 0.30× | window SLOWER |
| periodic | 10,000 | 256 | 540.80 ms | 4.37 ms | 3.40 ms | 11.35 ms | 1.28× | 0.30× | window SLOWER |
| periodic | 100,000 | 8 | 160.90 ms | 34.34 ms | 37.41 ms | 170.41 ms | 0.92× | 0.22× | window SLOWER |
| periodic | 100,000 | 64 | 1.14 s | 37.20 ms | 36.03 ms | 116.53 ms | 1.03× | 0.31× | window SLOWER |
| periodic | 100,000 | 256 | 4.69 s | 47.85 ms | 35.83 ms | 169.27 ms | 1.34× | 0.21× | window SLOWER |
| random-4 | 10,000 | 8 | 8.11 ms | 7.56 ms | 7.73 ms | 15.13 ms | 0.98× | 0.51× | window SLOWER |
| random-4 | 10,000 | 64 | 5.89 ms | 6.37 ms | 6.26 ms | 14.81 ms | 1.02× | 0.42× | window SLOWER |
| random-4 | 10,000 | 256 | 6.17 ms | 7.14 ms | 7.13 ms | 17.13 ms | 1.00× | 0.42× | window SLOWER |
| random-4 | 100,000 | 8 | 65.06 ms | 67.28 ms | 65.46 ms | 154.99 ms | 1.03× | 0.42× | window SLOWER |
| random-4 | 100,000 | 64 | 118.19 ms | 60.80 ms | 60.28 ms | 153.28 ms | 1.01× | 0.39× | window SLOWER |
| random-4 | 100,000 | 256 | 50.20 ms | 56.85 ms | 55.52 ms | 143.36 ms | 1.02× | 0.39× | window SLOWER |
| random-26 | 10,000 | 8 | 23.53 ms | 9.70 ms | 9.84 ms | 14.48 ms | 0.99× | 0.68× | window SLOWER |
| random-26 | 10,000 | 64 | 10.21 ms | 8.55 ms | 8.39 ms | 14.57 ms | 1.02× | 0.58× | window SLOWER |
| random-26 | 10,000 | 256 | 13.05 ms | 10.83 ms | 10.15 ms | 15.00 ms | 1.07× | 0.68× | window SLOWER |
| random-26 | 100,000 | 8 | 101.83 ms | 96.11 ms | 83.95 ms | 181.27 ms | 1.14× | 0.46× | window SLOWER |
| random-26 | 100,000 | 64 | 135.24 ms | 107.11 ms | 114.65 ms | 170.46 ms | 0.93× | 0.67× | window SLOWER |
| random-26 | 100,000 | 256 | 154.68 ms | 193.30 ms | 124.80 ms | 256.32 ms | 1.55× | 0.49× | window SLOWER |

`reference ÷ default` isolates the effect of the faster table-A build (same loops otherwise); `default ÷ window` > 1 means the window path was faster end-to-end.

## 5. `build_A` versus `build_A_fast` on their own

| pattern shape | m | build_A (reference) | build_A_fast | reference ÷ fast | ref comparisons | fast comparisons | fast table ops |
|---|---|---|---|---|---|---|---|
| all-distinct | 100 | 645.2 µs | 17.0 µs | 37.97× | 4,950 | 0 | 200 |
| all-distinct | 1,000 | 48.54 ms | 101.1 µs | 480.08× | 499,500 | 0 | 2,000 |
| all-distinct | 4,000 | 1.00 s | 409.4 µs | 2447.26× | 7,998,000 | 0 | 8,000 |
| all-distinct | 10,000 | 7.43 s | 1.16 ms | 6424.35× | 49,995,000 | 0 | 20,000 |
| all-equal | 100 | 17.8 µs | 9.7 µs | 1.84× | 99 | 0 | 200 |
| all-equal | 1,000 | 232.3 µs | 158.6 µs | 1.46× | 999 | 0 | 2,000 |
| all-equal | 4,000 | 1.70 ms | 605.0 µs | 2.81× | 3,999 | 0 | 8,000 |
| all-equal | 10,000 | 4.02 ms | 1.61 ms | 2.49× | 9,999 | 0 | 20,000 |
| periodic | 100 | 56.7 µs | 8.4 µs | 6.73× | 294 | 0 | 200 |
| periodic | 1,000 | 461.8 µs | 93.8 µs | 4.92× | 2,994 | 0 | 2,000 |
| periodic | 4,000 | 1.96 ms | 361.5 µs | 5.42× | 11,994 | 0 | 8,000 |
| periodic | 10,000 | 5.05 ms | 867.4 µs | 5.82× | 29,994 | 0 | 20,000 |
| random-4 | 100 | 72.7 µs | 17.8 µs | 4.09× | 388 | 0 | 200 |
| random-4 | 1,000 | 933.0 µs | 175.4 µs | 5.32× | 3,990 | 0 | 2,000 |
| random-4 | 4,000 | 3.91 ms | 722.2 µs | 5.41× | 15,984 | 0 | 8,000 |
| random-4 | 10,000 | 9.90 ms | 1.75 ms | 5.66× | 39,986 | 0 | 20,000 |
| random-26 | 100 | 280.7 µs | 17.6 µs | 15.99× | 1,995 | 0 | 200 |
| random-26 | 1,000 | 4.46 ms | 174.0 µs | 25.61× | 25,255 | 0 | 2,000 |
| random-26 | 4,000 | 11.10 ms | 370.5 µs | 29.97× | 103,465 | 0 | 8,000 |
| random-26 | 10,000 | 37.80 ms | 901.4 µs | 41.93× | 259,321 | 0 | 20,000 |
| unhashable-fallback | 100 | 222.3 µs | 285.4 µs | 0.78× | 4,950 | 4,950 | 0 |
| unhashable-fallback | 1,000 | 42.21 ms | 29.43 ms | 1.43× | 499,500 | 499,500 | 0 |

`unhashable-fallback` uses list symbols, so `build_A_fast` falls back to the reference (ratio ≈ 1 is expected there; it shows the fallback adds no meaningful cost).

## Where is the window path slower than the default?

Search phase, 36 inputs: window faster in **7**, no clear difference in **0**, slower in **29** (±10% band, window vs default).

End-to-end, 36 inputs: window faster in **7**, no clear difference in **1**, slower in **28**.

| shape | n | m | default ÷ window (search) | default comparisons | window comparisons | window ops |
|---|---|---|---|---|---|---|
| all-equal | 100,000 | 64 | 0.25× | 99,999 | 99,999 | 199,938 |
| all-equal | 10,000 | 8 | 0.29× | 9,999 | 9,999 | 19,994 |
| all-equal | 10,000 | 64 | 0.29× | 9,999 | 9,999 | 19,938 |
| all-equal | 10,000 | 256 | 0.29× | 9,999 | 9,999 | 19,746 |
| periodic | 10,000 | 64 | 0.30× | 10,000 | 9,997 | 19,940 |
| periodic | 100,000 | 256 | 0.30× | 100,000 | 99,997 | 199,748 |
| all-equal | 100,000 | 8 | 0.31× | 99,999 | 99,999 | 199,994 |
| periodic | 10,000 | 8 | 0.31× | 10,000 | 9,997 | 19,996 |
| all-equal | 100,000 | 256 | 0.31× | 99,999 | 99,999 | 199,746 |
| periodic | 100,000 | 64 | 0.34× | 100,000 | 99,997 | 199,940 |
| periodic | 10,000 | 256 | 0.34× | 10,000 | 9,997 | 19,748 |
| periodic | 100,000 | 8 | 0.34× | 100,000 | 99,997 | 199,996 |
| random-26 | 100,000 | 8 | 0.37× | 458,463 | 68,632 | 325,938 |
| random-4 | 100,000 | 64 | 0.40× | 191,359 | 73,238 | 312,432 |
| random-4 | 100,000 | 8 | 0.40× | 202,433 | 65,540 | 321,715 |
| random-4 | 10,000 | 64 | 0.42× | 20,316 | 6,576 | 32,178 |
| random-4 | 10,000 | 256 | 0.46× | 22,012 | 4,976 | 33,822 |
| random-4 | 100,000 | 256 | 0.46× | 156,000 | 94,789 | 285,191 |
| random-4 | 10,000 | 8 | 0.50× | 26,117 | 1,304 | 38,237 |
| random-26 | 10,000 | 64 | 0.58× | 47,843 | 6,721 | 32,155 |
| all-distinct/random-text | 10,000 | 8 | 0.66× | 59,054 | 0 | 38,776 |
| random-26 | 10,000 | 256 | 0.67× | 64,850 | 3,068 | 36,029 |
| random-26 | 10,000 | 8 | 0.68× | 65,267 | 0 | 36,793 |
| random-26 | 100,000 | 64 | 0.68× | 609,545 | 42,386 | 355,863 |
| all-distinct/periodic-text | 100,000 | 8 | 0.78× | 699,972 | 0 | 299,993 |
| all-distinct/periodic-text | 10,000 | 8 | 0.79× | 69,972 | 0 | 29,993 |
| random-26 | 100,000 | 256 | 0.79× | 768,132 | 14,225 | 383,101 |
| all-distinct/random-text | 10,000 | 64 | 0.89× | 202,716 | 0 | 39,982 |
| all-distinct/random-text | 100,000 | 8 | 0.90× | 586,228 | 0 | 388,158 |

**Why.** The window replaces a *scan* with *bookkeeping*: one dictionary push per text symbol, pops whenever the state falls back, and one lookup per new-symbol Compare, each through a Python-level method call. That pays off only when the scans it replaces are long. When the pattern repeats symbols, Compare takes the O(1) repeat branch, which the window does not speed up, yet the window is still maintained at every step (pure overhead); when scans stop early (random text, short patterns) the default does little work to begin with. In these inputs the window path performs a median of 1.9 counted operations (comparisons + window operations) for every comparison the default performs. A dictionary operation plus its method call costs more than one iteration of the default's scan loop in CPython, so equal operation counts would already favour the default.

## Which implementation do these measurements recommend?

End-to-end, 36 inputs, counting an implementation as *competitive* when it is the fastest of the three or within 10% of it:

| implementation | competitive in | worst slowdown vs the fastest | where |
|---|---|---|---|
| reference | 24 of 36 | 20.73× | all-distinct/periodic-text, n=100,000, m=256 |
| default | 26 of 36 | 18.25× | all-distinct/periodic-text, n=100,000, m=256 |
| window | 7 of 36 | 4.96× | periodic, n=100,000, m=8 |

Choosing between the two public paths (default vs window) by the larger competitive count, ties broken by the smaller worst slowdown, the measurements recommend the **default** path as the general-purpose choice (rule applied to this run only).

The window path was clearly faster than the default end-to-end in 7 of 36 inputs; these are the cases where opting in (`use_window=True`) paid off:

| shape | n | m | default ÷ window |
|---|---|---|---|
| all-distinct/periodic-text | 100,000 | 256 | 18.25× |
| all-distinct/periodic-text | 10,000 | 256 | 9.85× |
| all-distinct/periodic-text | 10,000 | 64 | 4.30× |
| all-distinct/periodic-text | 100,000 | 64 | 4.11× |
| all-distinct/random-text | 100,000 | 256 | 2.58× |
| all-distinct/random-text | 10,000 | 256 | 2.57× |
| all-distinct/periodic-text | 100,000 | 8 | 1.46× |

The reference implementation exists as an independent check, not as a speed option: it differs from the default only in building table A with the O(m²) `build_A`.

## Observations (computed from this run only)

- Search-phase ratio (default ÷ window) ranged from **0.25×** (all-equal, n=100,000, m=64) to **22.95×** (all-distinct/periodic-text, n=10,000, m=256); median over inputs 0.48×. The result depends on the input shape, so no single input supports a general claim of superiority.
- Search phase, reference ÷ default (identical loops, tables supplied): from 0.65× to 1.84×, median 1.01× (this spread is measurement noise).
- Exact matching: KMP's search was clearly faster than naive in 35 of 36 inputs and clearly slower in 0; the rest were within ±10%.
- naive_param was clearly slower than the default KMP search in 28 of 36 inputs.
- `build_A_fast` vs `build_A`: ratio from **0.78×** (unhashable-fallback, m=100) to **6424×** (all-distinct, m=10,000). The large ratios occur where the reference's O(m²) scan really is long (all-distinct patterns); for short or repetitive patterns the reference stops early and the two are close.

## Limitations

- One machine, one Python build, a shared/virtualized CPU: absolute times are not portable and run-to-run noise exists (see min/max in the CSV).
- Six synthetic shapes at a few sizes; real data (natural text, images as in the paper) is not covered.
- Large parameterized inputs were verified by sampling, not exhaustively (the small ones were).
- Counters exclude the implicit table-A construction inside the end-to-end calls.
- The recommendation rule (competitive count, then worst slowdown) is a simple heuristic over these synthetic inputs, not a statement about all workloads.
- The ±10% verdict band is a heuristic.
- In the exact-matching tables KMP was faster than naive almost everywhere. The paper's own exact-matching experiments (C++, its own inputs; as summarized in this project's presentation) reported KMP rarely beating naive. These Python results neither confirm nor contradict that: language, constant factors, inputs and hardware all differ, so the two are not comparable.
- Not a reproduction of the paper's C++ experiments; complexity statements above are theory, the tables are observations.
