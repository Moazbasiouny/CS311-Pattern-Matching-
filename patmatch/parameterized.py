"""Parameterized matching: the Compare operation (straightforward version).

Model used in this project
    There is ONE alphabet and every symbol is a parameter.  Two strings of equal
    length p-match (write S1 ~ S2) when a bijection between symbols turns one
    into the other, e.g. ABABCCBA ~ XYXYZZYX  (A->X, B->Y, C->Z).

What Compare does
    While matching a pattern against a window of the text we already know that
    the first i-1 pattern symbols p-match the first i-1 window symbols.
    Compare(i, j) answers one question for the next pair:

        "Given P[1..i-1] ~ T[j-i+1..j-1], does P[1..i] ~ T[j-i+1..j] hold?"

    It is an *incremental* test.  It is only correct under that assumption, so
    it must not be used as a stand-alone "are these two symbols equal?" test.

    The two cases (from the paper; P[i] is the pattern symbol, A = build_A(P)):
      * A[i] != i : P[i] equals the earlier symbol P[A[i]].  A bijection must
        send equal symbols to equal symbols, so the text symbol t_j must equal
        the text symbol aligned with P[A[i]], which is t_{j-i+A[i]}.
      * A[i] = i  : P[i] is a NEW symbol.  A bijection is one-to-one, so t_j
        must be different from every symbol already used in the window, i.e.
        from t_{j-1}, ..., t_{j-i+1}.

INDEXING
    The paper uses 1-based positions i, j.  The function below takes Python
    0-based positions and translates inside (see the comments):

        paper               Python argument / expression
        ------------------  ---------------------------------------------
        pattern position i  i0 = i - 1       (so A[i] is A[i0])
        text position j     j0 = j - 1       (so t_j is text[j0])
        window start        j0 - i0          (0-based index of t_{j-i+1})

    The table ``A`` is the list returned by ``build_A`` (0-indexed list whose
    values are paper positions).
"""

from typing import List, Optional, Sequence

from .stats import Stats
from .window import SlidingWindow


def compare(A: List[int], text: Sequence, i: int, j: int,
            stats: Optional[Stats] = None,
            window: Optional[SlidingWindow] = None) -> bool:
    """Compare(i, j): does pattern position i p-match text position j?

    ``i`` and ``j`` are 0-based (paper's i-1 and j-1).  The window is
    text[j - i : j + 1], so it must lie inside the text: 0 <= j - i and
    j < len(text).  Precondition: the first i pattern symbols already p-match
    text[j - i : j] (see the module docstring).

    Without ``window`` (Phase A, the reference version):
        O(1) when A[i] != i.  O(i) when A[i] = i, because the new symbol is
        compared with all i symbols before it in the window.

    With ``window`` (Phase B): a SlidingWindow that must currently hold exactly
    text[j - i : j] (same text object).  The answer is mathematically the same;
    only the A[i] = i case changes: instead of scanning the i symbols it asks
    the window "does t_j occur?", one dictionary lookup (expected O(1), see
    window.py for what that does and does not guarantee).  The A[i] != i case
    is untouched.  A window in the wrong position raises ValueError, so a
    caller that forgets to update the window fails loudly instead of silently
    returning a wrong answer.
    """
    if not 0 <= i < len(A):
        raise ValueError("i is outside the table A")
    if not 0 <= j < len(text):
        raise ValueError("j is outside the text")
    if j < i:
        raise ValueError("the window would start before the beginning of the text")
    if window is not None and (window.text is not text or
                               window.start != j - i or window.end != j):
        raise ValueError("window does not hold text[j - i : j] of this text")

    paper_i = i + 1                    # the paper's 1-based pattern position
    a = A[i]                           # the paper's A[paper_i], in 1 .. paper_i

    if a == paper_i:
        if window is not None:
            # Phase B: the window holds exactly t_{j-i+1}..t_{j-1}; "t_j differs
            # from all of them" is "t_j is not in the window".
            return not window.contains(text[j])
        # Case A[i] = i: P[i] is new.  Paper: t_j must differ from
        # t_{j-1}, ..., t_{j-i+1}  (paper_i - 1 symbols).  In 0-based text
        # indices these are text[j - i], ..., text[j - 1].
        for k in range(j - i, j):
            if stats is not None:
                stats.comparisons += 1
            if text[k] == text[j]:
                return False           # symbol already used: not one-to-one
        return True

    # Case A[i] != i: P[i] repeats the earlier symbol P[a].  Paper: compare t_j
    # with t_{j-i+a}.  With paper_j = j + 1 that paper index is
    # paper_j - paper_i + a, i.e. 0-based index j - i + a - 1.
    if stats is not None:
        stats.comparisons += 1
    return text[j - i + a - 1] == text[j]


# ---------------------------------------------------------------------------
# Phase 3: naive p-matching and the automaton (KMP-style) method
# ---------------------------------------------------------------------------
#
# The paper's method is "exactly KMP with every equality x = y replaced by the
# parameterized relation x ~ y", in the failure function as well as in the
# search.  Two facts make the KMP border chain valid for ~ (both follow from
# "a bijection restricted to a sub-window is still a bijection"):
#   * if S ~ S' then every prefix of S ~ the same prefix of S', and every
#     suffix of S ~ the same suffix of S';
#   * ~ is transitive.
# So the p-borders of P[1..i] form a chain, and the chain of P[1..l] sits inside
# that of P[1..i], exactly as for ordinary borders.
#
# Ordinary KMP asks "is pattern[k] == symbol?".  Here that question is replaced
# by Compare(k+1, j): "does pattern position k+1 p-match text position j, given
# that the k symbols before it already p-match?".  Plain equality can NOT
# replace it: ABA and XYX p-match although A != X.
#
# Differences from ordinary KMP worth knowing:
#   * fail[i] >= 1 for every i >= 2, because any single symbol p-matches any
#     other single symbol.  (Ordinary KMP often gives 0.)
#   * Compare's precondition always holds inside the loops below, because the
#     state k is only ever (a) a verified match length or (b) a value taken
#     from the failure table, which is again a verified p-border.

from .exact import check_pattern
from .prev_table import build_A, build_A_fast


def naive_param(pattern: Sequence, text: Sequence,
                stats: Optional[Stats] = None) -> List[int]:
    """All 0-based start positions where ``pattern`` p-matches ``text``.

    The textbook method: try every alignment s and test the window
    text[s : s+m] against the pattern with a fresh pair of dictionaries
    (symbol -> symbol forward and backward), which together say "bijection".
    Overlapping occurrences are found because every alignment is tried.

    Time O(n*m) worst case (m symbol pairs per window, n-m+1 windows), plus the
    dictionary cost.  Space O(min(m, sigma)).  ``stats.comparisons`` counts the
    symbol pairs examined.  Add 1 to each position for the paper's numbering.
    """
    check_pattern(pattern)
    m, n = len(pattern), len(text)
    found: List[int] = []
    for s in range(n - m + 1):                 # empty range if m > n
        forward: dict = {}
        backward: dict = {}
        ok = True
        for t in range(m):
            x, y = pattern[t], text[s + t]
            if stats is not None:
                stats.comparisons += 1
            if forward.setdefault(x, y) != y or backward.setdefault(y, x) != x:
                ok = False
                break
        if ok:
            found.append(s)
    return found


def kmp_param_failure_straightforward(pattern: Sequence,
                                      A: Optional[List[int]] = None,
                                      stats: Optional[Stats] = None) -> List[int]:
    """Parameterized failure function, Phase A (reference, no sliding window).

    Kept unchanged as the reference for cross-checking the optimized version.

    Returns ``fail`` of length m+1 (index 0 unused, kept 0) with, for 1 <= i <= m,

        fail[i] = largest l < i such that P[1..l] ~ P[i-l+1..i]   (0 if none)

    where ~ is the parameterized relation.  Indices here are the paper's
    1-based lengths, exactly as in ``kmp_failure``.

    Construction = the KMP failure loop with Compare as the test, matching the
    pattern against itself.  With j the 0-based position of the new symbol
    (paper position i = j+1) and k = fail[j] the current border length:

        while Compare(k, j) fails:  k = fail[k]      # fall back along borders
        k = k + 1;  fail[j+1] = k

    Compare(0, j) always succeeds (a single symbol always p-matches), so the
    loop ends.  Compare reads the text argument as the pattern itself.

    Time: O(m) Compare calls (the standard KMP amortization); each call costs
    O(1) or O(i) (see ``compare``), so O(m^2) symbol comparisons worst case
    with this straightforward Compare.
    """
    check_pattern(pattern)
    if A is None:
        A = build_A(pattern)
    elif len(A) != len(pattern):
        raise ValueError("table A must have length len(pattern)")
    m = len(pattern)
    fail = [0] * (m + 1)
    k = 0                                      # k = fail[j] when entering step j
    for j in range(1, m):                      # j = 1 .. m-1: new symbol P[j+1]
        while not compare(A, pattern, k, j, stats):
            k = fail[k]                        # next shorter p-border of P[1..j]
        k += 1
        fail[j + 1] = k
    return fail


def kmp_param_search_straightforward(pattern: Sequence, text: Sequence,
                                     fail: Optional[List[int]] = None,
                                     A: Optional[List[int]] = None,
                                     stats: Optional[Stats] = None) -> List[int]:
    """All 0-based start positions where ``pattern`` p-matches ``text``.

    Phase A (reference, no sliding window), kept unchanged for cross-checking.

    The KMP automaton run with Compare.  State k (0 <= k < m) means: the last
    k text symbols p-match P[1..k].  For each text position j:

        while Compare(k, j) fails:  k = fail[k]      # fall back, keep a p-border
        k = k + 1                                    # success transition
        if k == m:  report j-m+1;  k = fail[m]       # accepting state, overlap

    Overlapping occurrences are found because after a report we fall back to
    the longest p-border instead of restarting from 0.

    Time: at most 2n Compare calls (state k rises by 1 per text symbol and every
    failed call lowers it), plus O(m) Compare calls for the table.  With the
    straightforward Compare each call may cost O(k), so the worst case is
    O(n*m) symbol comparisons; repeat-heavy inputs cost O(n).  The paper's
    O(n log sigma) needs the later optimization.
    """
    check_pattern(pattern)
    if A is None:
        A = build_A(pattern)
    elif len(A) != len(pattern):
        raise ValueError("table A must have length len(pattern)")
    m, n = len(pattern), len(text)
    if fail is None:
        fail = kmp_param_failure_straightforward(pattern, A, stats)
    elif len(fail) != m + 1:
        raise ValueError("failure table must have length len(pattern) + 1")
    found: List[int] = []
    k = 0
    for j in range(n):
        while not compare(A, text, k, j, stats):
            k = fail[k]
        k += 1
        if k == m:
            found.append(j - m + 1)
            k = fail[m]
    return found


# ---------------------------------------------------------------------------
# Phase B: the same algorithms with the sliding-window Compare (OPT-IN)
# ---------------------------------------------------------------------------
#
# DEFAULT MODE.  kmp_param_failure / kmp_param_search default to use_window=False,
# i.e. the window-free loops (the table is built with build_A_fast when A is not
# supplied; the _straightforward functions themselves still use build_A).  The window path is an explicit opt-in (use_window=True).  The
# reason is measured, not theoretical: in the benchmark suite
# (benchmarks/results/report.md) the window search was slower on 26 of 36 inputs,
# and clearly faster only where scans are long (all-distinct patterns, larger m).
# Both paths return identical results; only speed and symbol requirements differ.
#
# The loops are the Phase A loops plus ONE extra duty: keep a SlidingWindow
# equal to the previous k text symbols, text[j-k : j], whenever Compare(k, j)
# is called.  The window follows the KMP state exactly:
#
#     success         k -> k+1      push_right()  (adds text[j], j moves on)
#     mismatch        k -> fail[k]  shrink_to(fail[k])   (drop oldest symbols)
#     after a match   k=m -> fail[m] shrink_to(fail[m])
#
# Every symbol is pushed once and popped at most once per run, so the window
# costs O(n) dictionary operations in total (expected O(n), see window.py),
# instead of an O(k) rescan on each Compare in the new-symbol case.
#
# Complexity vs the paper (do not conflate them):
#   * The paper's bound O(n log sigma) comes from a balanced search tree: a
#     DETERMINISTIC bound in a comparison model, symbols only need an order.
#   * Here: Compare calls <= 2n, each O(1) EXPECTED via hashing (symbols must be
#     hashable).  Total EXPECTED O(n + m) dictionary operations, including the
#     table A, which the opt-in path builds with build_A_fast (expected
#     O(m); an unhashable symbol makes it fall back to the O(m^2) reference for
#     that call).  A pathological hash collision pattern could make single
#     operations slow, so there is no worst-case O(n + m) claim.  We do NOT
#     claim to reproduce the paper's balanced-tree bound.


def kmp_param_failure(pattern: Sequence, A: Optional[List[int]] = None,
                      stats: Optional[Stats] = None, *,
                      use_window: bool = False) -> List[int]:
    """Parameterized failure function.

    ``use_window=False`` (DEFAULT) runs the window-free reference loop
    (``kmp_param_failure_straightforward``).  ``use_window=True`` is the opt-in
    Phase B version below.  Both return the same table:

        fail[i] = largest l < i such that P[1..l] ~ P[i-l+1..i]   (0 if none)

    The pattern is matched against itself, so the window slides over the
    pattern.  Loop (j = 0-based position of the new symbol, k = border length):

        while not Compare(k, j):  k = fail[k]; window.shrink_to(k)
        k += 1;                   window.push_right();   fail[j+1] = k

    Time, default path: O(m) Compare calls, O(m^2) symbol comparisons worst case
    (see ``kmp_param_failure_straightforward``); works for any symbols that
    support ==.  Time, ``use_window=True``: O(m) Compare calls and expected O(m)
    dictionary operations; needs hashable symbols (TypeError otherwise).  If ``A``
    is omitted, both paths build it with ``build_A_fast`` (expected O(m); silently
    falls back to the O(m^2) ``build_A`` for unhashable symbols).  The
    ``_straightforward`` reference functions always use ``build_A``.
    """
    if not use_window:
        check_pattern(pattern)
        if A is None:
            A = build_A_fast(pattern)          # fast table, still no window
        return kmp_param_failure_straightforward(pattern, A, stats)
    check_pattern(pattern)
    if A is None:
        A = build_A_fast(pattern)
    elif len(A) != len(pattern):
        raise ValueError("table A must have length len(pattern)")
    m = len(pattern)
    fail = [0] * (m + 1)
    window = SlidingWindow(pattern, position=1, stats=stats)  # empty, at index 1
    k = 0                                      # window == pattern[j-k : j]
    for j in range(1, m):
        while not compare(A, pattern, k, j, stats, window):
            k = fail[k]
            window.shrink_to(k)                # keep the last k symbols
        k += 1
        window.push_right()                    # add pattern[j]
        fail[j + 1] = k
    return fail


def kmp_param_search(pattern: Sequence, text: Sequence,
                     fail: Optional[List[int]] = None,
                     A: Optional[List[int]] = None,
                     stats: Optional[Stats] = None, *,
                     use_window: bool = False) -> List[int]:
    """All 0-based start positions where ``pattern`` p-matches ``text``.

    ``use_window=False`` (DEFAULT) runs the window-free reference automaton
    (``kmp_param_search_straightforward``).  ``use_window=True`` is the opt-in
    Phase B version: the same automaton with a sliding window of the last k text
    symbols.  Both return the same list.  Opt-in loop:

        while not Compare(k, j):  k = fail[k]; window.shrink_to(k)
        k += 1;                   window.push_right()
        if k == m:  report j-m+1; k = fail[m]; window.shrink_to(k)

    Time, default path: at most 2n Compare calls; a new-symbol Compare scans the
    window, so O(n*m) symbol comparisons in the worst case.  Any symbols that
    support == work.  If ``A`` is omitted it is built with ``build_A_fast``
    (expected O(m); unhashable symbols fall back to the O(m^2) ``build_A``).  The
    ``_straightforward`` reference functions always use ``build_A``.

    Time, ``use_window=True``: at most 2n Compare calls; the window adds at most
    n pushes, n pops and 2n lookups.  Expected O(n) dictionary operations
    (hashing); worst case per operation is not O(1).  Needs hashable symbols
    (TypeError otherwise).  ``A`` is built with ``build_A_fast`` (expected O(m))
    and ``fail`` with the window version, unless supplied.  The paper's
    O(n log sigma) bound is a different, deterministic bound (balanced tree)
    and is not reproduced here.

    Which is faster depends on the input (see the benchmark report): the window
    helps when scans are long, and costs extra bookkeeping when they are not.
    """
    if not use_window:
        check_pattern(pattern)
        if A is None:
            A = build_A_fast(pattern)          # fast table, still no window
        return kmp_param_search_straightforward(pattern, text, fail, A, stats)
    check_pattern(pattern)
    if A is None:
        A = build_A_fast(pattern)
    elif len(A) != len(pattern):
        raise ValueError("table A must have length len(pattern)")
    m, n = len(pattern), len(text)
    if fail is None:
        fail = kmp_param_failure(pattern, A, stats, use_window=True)
    elif len(fail) != m + 1:
        raise ValueError("failure table must have length len(pattern) + 1")
    found: List[int] = []
    window = SlidingWindow(text, stats=stats)  # empty, at index 0
    k = 0                                      # window == text[j-k : j]
    for j in range(n):
        while not compare(A, text, k, j, stats, window):
            k = fail[k]
            window.shrink_to(k)
        k += 1
        window.push_right()                    # add text[j]
        if k == m:
            found.append(j - m + 1)
            k = fail[m]
            window.shrink_to(k)
    return found
