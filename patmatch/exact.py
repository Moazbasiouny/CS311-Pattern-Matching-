"""Exact string matching: the naive algorithm and the KMP automaton.

Problem (exact string matching)
    Given a text T of length n and a pattern P of length m, find every position
    where P occurs in T, i.e. every start position s such that
    T[s + i] = P[i] for all i = 0 .. m-1.  Occurrences may overlap.

Conventions used in this code
    * Sequences are indexed from 0, as usual in Python, so a returned position
      ``s`` means "the pattern occurs at text[s : s + m]".  The paper counts
      positions from 1, so add 1 to compare with the paper's notation.
    * The KMP automaton has states 0 .. m.  State ``i`` means "the last i text
      symbols read equal the first i pattern symbols".  State m is accepting.
    * The failure function follows the paper's definition:
          delta_f(i) = length of the longest *proper* prefix of P[1..i]
                       that is also a suffix of P[1..i]
      It is stored in a list ``fail`` of length m + 1 with ``fail[i] = delta_f(i)``
      for i = 1 .. m.  ``fail[0]`` is a placeholder (0) because state 0 has no
      failure link.

Inputs may be any indexable sequences of comparable symbols (str, list, tuple).
"""

from typing import List, Optional, Sequence

from .stats import Stats

EMPTY_PATTERN_MESSAGE = "pattern must be non-empty"


def check_pattern(pattern: Sequence) -> None:
    """Reject the empty pattern.

    The paper assumes m >= 1, so the empty pattern is outside its definitions.
    Every algorithm in this project raises the same error for it.
    """
    if len(pattern) == 0:
        raise ValueError(EMPTY_PATTERN_MESSAGE)


# --------------------------------------------------------------------------
# Naive algorithm
# --------------------------------------------------------------------------
def naive_exact(pattern: Sequence, text: Sequence,
                stats: Optional[Stats] = None) -> List[int]:
    """Find all occurrences of ``pattern`` in ``text`` with the naive method.

    Try every alignment ``s``; compare pattern and text symbol by symbol and
    stop at the first mismatch.

    Time: O(n*m) in the worst case (for example text A^n, pattern A^(m-1)B
    costs m comparisons at each of the n-m+1 alignments).  On random text a
    mismatch usually appears after very few comparisons.
    """
    check_pattern(pattern)
    m, n = len(pattern), len(text)
    occurrences = []
    for s in range(n - m + 1):          # empty range when m > n
        for i in range(m):
            if stats is not None:
                stats.comparisons += 1
            if text[s + i] != pattern[i]:
                break                    # mismatch: try the next alignment
        else:                            # no break: all m symbols matched
            occurrences.append(s)
    return occurrences


# --------------------------------------------------------------------------
# KMP automaton
# --------------------------------------------------------------------------
def kmp_failure(pattern: Sequence, stats: Optional[Stats] = None) -> List[int]:
    """Build the KMP failure function ``fail`` (``fail[i] = delta_f(i)``).

    Idea: ``fail[i]`` is computed from ``fail[i-1]``.  Let k = fail[i-1], so
    P[1..k] is the longest proper prefix of P[1..i-1] that is also its suffix.
    If the next symbol P[i] equals P[k+1], the border grows to k+1.  Otherwise
    try the next shorter border, which is fail[k], and repeat.

    Example: kmp_failure("ABAB") == [0, 0, 0, 1, 2]
             (delta_f(1)=0, delta_f(2)=0, delta_f(3)=1, delta_f(4)=2)

    Time: O(m).  k increases by at most 1 per symbol and every fallback
    decreases it, so there are at most 2(m-1) comparisons in total.
    """
    check_pattern(pattern)
    m = len(pattern)
    fail = [0] * (m + 1)                 # fail[0] and fail[1] are 0
    k = 0                                # current border length
    for i in range(2, m + 1):
        symbol = pattern[i - 1]          # this is P[i] in 1-based notation
        while True:
            if stats is not None:
                stats.comparisons += 1
            if pattern[k] == symbol:     # P[k+1] == P[i]: border grows
                k += 1
                break
            if k == 0:                   # no shorter border left
                break
            k = fail[k]                  # fall back to the next shorter border
        fail[i] = k
    return fail


def kmp_search(pattern: Sequence, text: Sequence,
               fail: Optional[List[int]] = None,
               stats: Optional[Stats] = None) -> List[int]:
    """Find all occurrences of ``pattern`` in ``text`` with the KMP automaton.

    We run the automaton over the text, keeping the current ``state``.
      * Success transition: if the next text symbol equals P[state+1], go to
        state + 1.
      * Failure link: otherwise go to fail[state] and compare again with the
        same text symbol.  If state is already 0, just move on in the text.
      * State m means an occurrence ends at the current symbol; report it and
        continue from fail[m], so overlapping occurrences are found too.
    The text pointer never moves backwards.

    ``fail`` may be passed in (to reuse a table or to count search comparisons
    separately); otherwise it is built here and its comparisons are counted in
    ``stats`` as well.

    Time: O(n) after O(m) preprocessing.  The state rises by at most 1 per text
    symbol and every failure step lowers it, so the search makes at most 2n
    comparisons.
    """
    check_pattern(pattern)
    m = len(pattern)
    if fail is None:
        fail = kmp_failure(pattern, stats)
    elif len(fail) != m + 1:
        raise ValueError("failure table must have length len(pattern) + 1")

    occurrences = []
    state = 0
    for j, symbol in enumerate(text):
        while True:
            if stats is not None:
                stats.comparisons += 1
            if pattern[state] == symbol:  # success transition
                state += 1
                break
            if state == 0:                # mismatch in the start state
                break
            state = fail[state]           # failure link, same text symbol
        if state == m:                    # accepting state: occurrence found
            occurrences.append(j - m + 1)
            state = fail[m]               # continue; allows overlaps
    return occurrences
