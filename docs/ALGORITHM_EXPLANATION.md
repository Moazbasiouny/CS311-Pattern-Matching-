# Algorithm Explanation

This document explains, step by step, the algorithms implemented in the `patmatch` package. It is
written for a student who knows basic programming and wants to understand (and present) *why* each
algorithm works. Every example output below was produced by running the project's code. The
reference is the paper *On the Practical Power of Automata in Pattern Matching* (Ora Amir, Amihood Amir,
Aviezri Fraenkel, David Sarne; arXiv:2207.08120), but the code is an independent implementation.

Contents: [1. Conventions](#1-conventions) · [2. Exact matching](#2-exact-matching) ·
[3. Parameterized matching](#3-parameterized-matching) · [4. Table A](#4-table-a) ·
[5. Compare](#5-the-compare-operation) · [6. The parameterized failure function](#6-the-parameterized-failure-function) ·
[7. The parameterized search](#7-the-parameterized-search) · [8. The sliding window](#8-the-sliding-window-optimization) ·
[9. Choosing a mode](#9-which-mode-should-i-use)

## 1. Conventions

* The text is `T` with length `n`; the pattern is `P` with length `m >= 1`. The empty pattern is not
  allowed (`ValueError("pattern must be non-empty")`).
* **Returned positions are 0-based**: position `s` means the pattern matches `T[s : s + m]`.
* The paper numbers symbols from 1 (`P[1]` is the first symbol). In formulas below `P[i]` is the
  paper's 1-based symbol, which is `pattern[i - 1]` in Python. Tables `fail` and `A` hold the paper's
  *values* (lengths and positions, counted from 1) even though Python lists are indexed from 0.
* Occurrences may overlap, and all of them are reported.

## 2. Exact matching

### 2.1 Naive algorithm (`naive_exact`)

Try every alignment `s = 0 .. n-m`. Compare `P[0]` with `T[s]`, `P[1]` with `T[s+1]`, and so on; stop at
the first mismatch. If all `m` symbols match, report `s`. In the worst case (text `AAAA...A`, pattern
`AA...AB`) each of the `n-m+1` alignments costs `m` comparisons, so the time is O(n·m).

### 2.2 KMP: the failure function (`kmp_failure`)

KMP never re-reads text symbols. It remembers *how much of the pattern is currently matched* in a
number called the **state** `k`: "the last `k` text symbols equal `P[1..k]`".

When a mismatch occurs in state `k`, the pattern is not restarted from scratch. Instead we ask: what
is the longest *shorter* prefix of `P` that is still a valid match for the text we have read? Because
the last `k` text symbols equal `P[1..k]`, such a prefix must be both a prefix and a suffix of `P[1..k]`:
a **border**. The failure function stores it:

```
fail[i] = length of the longest proper prefix of P[1..i] that is also a suffix of P[1..i]
```

It is built left to right. Let `k = fail[i-1]`. If `P[i] == P[k+1]` the border grows to `k+1`.
Otherwise try the next shorter border, `fail[k]`, and repeat; if none is left, `fail[i] = 0`.

Worked example, `P = ABAB`: `fail = [0, 0, 0, 1, 2]` (index 0 is a placeholder).

| i | prefix `P[1..i]` | longest proper border | `fail[i]` |
|---|---|---|---|
| 1 | A | none | 0 |
| 2 | AB | none | 0 |
| 3 | ABA | `A` | 1 |
| 4 | ABAB | `AB` | 2 |

### 2.3 KMP: the search (`kmp_search`)

Keep a state `k`, initially 0. For every text symbol `t`:

1. While `k > 0` and `P[k+1] != t`: set `k = fail[k]` (fall back, same text symbol).
2. If `P[k+1] == t`: `k = k + 1`.
3. If `k == m`: an occurrence ends here; report `j - m + 1` and set `k = fail[m]` (so overlapping
   occurrences are found).

`k` rises by at most 1 per text symbol and every fall-back lowers it, so the total number of
fall-backs is at most `n`; the search makes at most `2n` comparisons: O(n) after O(m) preprocessing.
Example: `kmp_search("aba", "ababa")` returns `[0, 2]` (the two occurrences overlap at the middle `a`).

## 3. Parameterized matching

Two strings of equal length **p-match** (`S1 ~ S2`) if there is a *bijection* (a one-to-one and onto
renaming) between their symbols that turns `S1` into `S2`.

| `S1` | `S2` | p-match? | reason |
|---|---|---|---|
| `ABAB` | `XYXY` | yes | A→X, B→Y |
| `ABAB` | `QRQR` | yes | A→Q, B→R |
| `ABABCCBA` | `XYXYZZYX` | yes | A→X, B→Y, C→Z |
| `ABAB` | `XXYY` | no | positions 1 and 3 hold the same symbol in `S1` but different symbols in `S2` |
| `ABA` | `XYX` | yes | even though `A != X` |
| `ABC` | `XXY` | no | `A` and `B` are different but both would map to `X` (not one-to-one) |

Parameterized matching asks for **all positions `s` such that `P ~ T[s : s+m]`**. A bijection needs
two rules: equal pattern symbols must meet equal text symbols, and *different* pattern symbols must meet
*different* text symbols. Ordinary equality cannot express this, which is why exact KMP cannot be used
unchanged.

**Why KMP still works.** The KMP loop only needs two properties, and p-matching has both:

1. If `S ~ S'`, then every prefix of `S` p-matches the same-length prefix of `S'`, and every suffix of
   `S` p-matches the corresponding suffix of `S'` (a bijection restricted to a part of the string is still
   a bijection).
2. `~` is transitive (composing two bijections gives a bijection).

Therefore the "borders" of a prefix, now meaning *p-borders*, form a chain exactly like ordinary
borders. The paper's method is **KMP with every test "is `x` equal to `y`?" replaced by the
parameterized test Compare**, in the failure function as well as in the search.

Two consequences visible in the results: the parameterized failure function is generally *larger*
than the exact one (for `ABAB` it is `[0, 0, 1, 2, 3]` against `[0, 0, 0, 1, 2]`), and `fail[i] >= 1`
for all `i >= 2`, because any single symbol p-matches any other single symbol.

## 4. Table A

To apply Compare in constant time, the pattern is preprocessed into **Table A**:

```
A[i] = the largest k with 1 <= k < i such that P[k] = P[i];   if there is no such k, A[i] = i.
```

`A[i]` points back to the closest earlier copy of the symbol `P[i]`. `A[i] = i` means `P[i]` is *new*.

Worked example, `P = ABABCCBA`:

| i | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| `P[i]` | A | B | A | B | C | C | B | A |
| `A[i]` | 1 | 2 | 1 | 2 | 5 | 5 | 4 | 3 |

For example `A[7] = 4` because `P[7] = B` and the closest earlier `B` is `P[4]` (not `P[2]`); `A[5] = 5`
because `C` has not appeared before position 5. In Python, `build_A_fast("ABABCCBA")` returns
`[1, 2, 1, 2, 5, 5, 4, 3]`.

Two builders produce the same table:

* `build_A` (also named `build_A_straightforward`): for each `i`, walk backwards from `i-1` until an equal
  symbol is found. Needs only `==`; O(m²) in the worst case (all symbols distinct). This is the reference.
* `build_A_fast`: one pass with a dictionary `last_seen[symbol] = position`. Then
  `A[i] = last_seen.get(P[i], i)` and `last_seen[P[i]] = i`. Two dictionary operations per position:
  *expected* O(m). It needs hashable symbols and falls back to `build_A` for unhashable ones.

## 5. The Compare operation

While matching `P` against a window of the text we maintain the knowledge that the first `i-1` pattern
symbols already p-match the first `i-1` window symbols. `Compare(i, j)` answers one incremental question:

> Given `P[1..i-1] ~ T[j-i+1..j-1]`, does `P[1..i] ~ T[j-i+1..j]` hold?

**Precondition.** The answer is correct *only if* `P[1..i-1] ~ T[j-i+1..j-1]` already holds. Compare is
not a stand-alone "are these two symbols equal?" test. Inside the KMP loops the precondition always
holds, because the state `k` is either a verified match length or a value taken from the failure table,
which is again a verified p-border.

There are two cases, selected by Table A:

* **`A[i] != i` (the pattern symbol repeats `P[A[i]]`).** A bijection sends equal symbols to equal
  symbols, so the text symbol `t_j` must equal the text symbol aligned with `P[A[i]]`, which is
  `t_{j-i+A[i]}`. One comparison.
* **`A[i] = i` (the pattern symbol is new).** A bijection is one-to-one, so `t_j` must differ from
  *every* symbol already used in the window, `t_{j-i+1}, ..., t_{j-1}`. Without further help this is a scan
  of up to `i-1` symbols.

Why these two checks are enough: because the first `i-1` symbols already p-match, the existing renaming
is fixed on the symbols seen so far. A repeated symbol must follow it; a new symbol must map to something
not yet used.

Small example: `P = ABA` (`A = [1, 2, 1]`), window `XYX`. Compare(2, ·) sees `A[2] = 2` (new): is `Y`
different from `X`? yes. Compare(3, ·) sees `A[3] = 1` (repeat of `P[1]`): is the third text symbol equal to
the first one, `X`? yes. So `ABA ~ XYX`. With window `XYZ` the last check fails (`Z != X`).

In the code, `compare(A, text, i, j, ...)` takes 0-based `i` and `j` and translates to the paper's indexing
internally.

## 6. The parameterized failure function

`kmp_param_failure` defines

```
fail[i] = the largest l < i such that P[1..l] ~ P[i-l+1..i]     (0 if none)
```

and builds it with the exact-KMP loop, matching the pattern *against itself* and using Compare as the
test:

```
k = 0
for each position i = 2 .. m (paper numbering):
    while not Compare(k+1, i):   k = fail[k]       # fall back along p-borders
    k = k + 1
    fail[i] = k
```

(`Compare(k+1, i)` tests pattern position `k+1` against pattern position `i`. In the code the loop variable is
`j = i - 1`, the 0-based index of the new symbol, and `compare` receives the 0-based pair `(k, j)`.)

(`Compare(0, j)` always succeeds, since a single symbol p-matches any symbol, so the loop terminates.)

Worked trace for `P = ABABCCBA` (`A = [1, 2, 1, 2, 5, 5, 4, 3]`). Each line is one real Compare call made by
`kmp_param_failure_straightforward`; `k` is the current border length, `j` the 0-based index of the new
symbol, and the call tests pattern symbol `P[k+1]` against pattern position `j+1`:

| call | `P[k+1]` against position `j+1` | result | effect |
|---|---|---|---|
| Compare(k=0, j=1) | A vs B | True | `fail[2] = 1` |
| Compare(k=1, j=2) | B vs A | True | `fail[3] = 2` |
| Compare(k=2, j=3) | A vs B | True | `fail[4] = 3` |
| Compare(k=3, j=4) | B vs C | False | fall back: `k = fail[3] = 2` |
| Compare(k=2, j=4) | A vs C | False | fall back: `k = fail[2] = 1` |
| Compare(k=1, j=4) | B vs C | True | `fail[5] = 2` |
| Compare(k=2, j=5) | A vs C | False | fall back: `k = 1` |
| Compare(k=1, j=5) | B vs C | False | fall back: `k = 0` |
| Compare(k=0, j=5) | A vs C | True | `fail[6] = 1` |
| Compare(k=1, j=6) | B vs B | True | `fail[7] = 2` |
| Compare(k=2, j=7) | A vs A | False | fall back: `k = 1` |
| Compare(k=1, j=7) | B vs A | True | `fail[8] = 2` |

Result: `fail = [0, 0, 1, 2, 3, 2, 1, 2, 2]`, as printed by the demo. The entry `fail[4] = 3`
says `ABA ~ BAB`: the prefix `ABA` p-matches the suffix `BAB` through A→B, B→A.

## 7. The parameterized search

`kmp_param_search` is exact KMP with Compare as the test. State `k` means "the last `k` text symbols
p-match `P[1..k]`".

```
k = 0
for each text position j:       # Compare(k+1, j): pattern position k+1 against text position j
    while not Compare(k+1, j):   k = fail[k]       # fall back, keep a p-border
    k = k + 1                                       # success transition
    if k == m:  report j - m + 1;  k = fail[m]      # accepting state; allows overlaps
```

Worked trace: `P = ABA`, text `XYXYXZ`; `A = [1, 2, 1]`, `fail = [0, 0, 1, 2]`. Every line is a real Compare call
of `kmp_param_search_straightforward`; `k` is the state *before* the call:

| text position `j` | symbol | Compare with `k` | result | state after |
|---|---|---|---|---|
| 0 | X | k=0 | True | 1 |
| 1 | Y | k=1 | True | 2 |
| 2 | X | k=2 | True | 3 = m → report **0**, then `k = fail[3] = 2` |
| 3 | Y | k=2 | True | 3 → report **1**, `k = 2` |
| 4 | X | k=2 | True | 3 → report **2**, `k = 2` |
| 5 | Z | k=2 | False | `k = fail[2] = 1` |
| 5 | Z | k=1 | True | 2 |

Result `[0, 1, 2]`: `ABA` p-matches `XYX`, `YXY` and `XYX` (windows starting at 0, 1 and 2). The failure from
state 2 at `Z` (`Z != X`, the symbol aligned with `A`) falls back to the border of length 1, from which `Z`
is accepted as a new symbol.

Cost: the state rises at most once per text symbol and every failed Compare lowers it, so there are at most
`2n` Compare calls. Each Compare costs O(1) in the repeat case and a scan of up to `m` symbols in the
new-symbol case. This is why the straightforward search can take O(n·m) symbol comparisons in the worst case
(many Compare calls that each scan a long window), even though the number of Compare calls is at most 2n.

## 8. The sliding-window optimization

The expensive case is a **new** pattern symbol (`A[k+1] = k+1`): Compare must check that `t_j` does not
occur among the last `k` text symbols. The window mode answers this with a dictionary instead of a scan.

**`SlidingWindow`** stores the multiset of the last `k` text symbols, `text[start:end]`, as a dictionary
`symbol -> count`. It changes in only two ways, mirroring how the KMP state moves:

* `push_right()` adds `text[end]` (success transition, `k → k+1`);
* `pop_left()` removes `text[start]`; `shrink_to(s)` calls it until `s` symbols remain (failure transition
  `k → fail[k]`, and the fall-back after a match).

Each text symbol is pushed once and popped at most once, so a whole search performs at most `n` pushes, `n`
pops and `2n` lookups (`contains`): at most `4n` dictionary operations, *expected* O(1) each. Compare then
answers the new-symbol case with `not window.contains(t_j)`.

Window contents in a real run, `P = ABC` (all symbols new), text `xyzxyxz`, result `[0, 1, 2, 4]`:

| `j` | symbol | `k` | window `text[j-k : j]` | counts | Compare |
|---|---|---|---|---|---|
| 0 | x | 0 | `''` | {} | True |
| 1 | y | 1 | `x` | {x:1} | True |
| 2 | z | 2 | `xy` | {x:1, y:1} | True |
| 3 | x | 2 | `yz` | {y:1, z:1} | True |
| 4 | y | 2 | `zx` | {z:1, x:1} | True |
| 5 | x | 2 | `xy` | {x:1, y:1} | **False** (x is already in the window) |
| 5 | x | 1 | `y` | {y:1} | True (after `shrink_to(fail[2] = 1)`) |
| 6 | z | 2 | `yx` | {y:1, x:1} | True |

**Safety.** `compare(..., window=w)` raises `ValueError` if the window does not hold exactly
`text[j-i : j]` of the same text, so a caller that forgets to update the window fails loudly instead of
returning a wrong answer. The unit tests also check the window's invariant (`counts` equals the multiset of
`text[start:end]`) after every operation.

**When it helps.** When scans are long: patterns whose symbols are mostly new (all-distinct patterns) and a
large `m`. A scan costs O(k); a lookup costs one dictionary operation. In the standard benchmark run the
window path was up to 18.25× faster end-to-end (all-distinct pattern, periodic text, n = 100,000, m = 256).

**When it hurts.** When scans are short or absent. If the pattern repeats symbols, Compare takes the cheap
one-comparison branch, which the window does not speed up, yet the window is still pushed and popped at every
step (pure overhead). In the standard run, `all-equal`, n = 100,000, m = 64: the window search was about four
times *slower* (ratio 0.25×). Each dictionary operation is also a Python method call, so equal operation
counts already favour the scan. Overall the window path was slower than the default in 29 of 36 search-phase
inputs, which is why it is opt-in.

**Requirement and guarantee.** Symbols must be hashable. The bound is *expected* O(n) dictionary operations
(hash-table average case), not a deterministic worst-case guarantee. The paper's O(n log σ) bound uses a
balanced search tree and is deterministic; it is **not** what is implemented here.

## 9. Which mode should I use?

| Situation | Mode |
|---|---|
| General use | **default**: `kmp_param_search(pattern, text)` |
| Long patterns with mostly distinct symbols, hashable symbols | **window**: `use_window=True` |
| Unhashable symbols (for example lists) | **default** (window mode raises `TypeError`) |
| Cross-checking another implementation | **reference**: `kmp_param_search_straightforward` |

All three return identical lists; the unit tests and every benchmark run check this. For measured timings
see the benchmark report; for bounds see [COMPLEXITY.md](COMPLEXITY.md).
