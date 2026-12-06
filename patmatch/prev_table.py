"""Table A: the "previous occurrence" table used for parameterized matching.

Two implementations, same output
    build_A_straightforward   (alias: build_A)  O(m^2) worst case, the REFERENCE.
                              Needs only ==, so it accepts any symbols.
    build_A_fast              expected O(m), one dictionary pass.  Needs hashable
                              symbols; falls back to the reference automatically
                              for unhashable ones (see its docstring).
``build_A`` keeps its original behaviour and name (existing code and tests rely
on it, including its comparison counts).  The public parameterized KMP functions
(default and ``use_window=True``) build table A with ``build_A_fast`` when no
table is passed; the ``_straightforward`` reference functions use ``build_A``.

Definition (from the paper, 1-based positions)
    A[i] = the largest k with 1 <= k < i such that P[k] = P[i];
    if there is no such k, then A[i] = i.

So A[i] points back to the closest earlier copy of the symbol P[i], and
A[i] = i means "P[i] is a symbol that has not appeared before in P[1..i-1]".

INDEXING (read this before using the table)
    The paper counts positions from 1; Python counts from 0.  To keep the code
    checkable against the paper, ``build_A`` returns the paper's table as is:

        paper notation          Python
        ----------------------  ----------------------------------------------
        pattern symbol P[i]     pattern[i - 1]
        table entry A[i]        table[i - 1]      (the list is 0-indexed)
        the VALUE of A[i]       still a paper position in 1 .. i  (NOT shifted)

    Example: build_A("ABABCCBA") == [1, 2, 1, 2, 5, 5, 4, 3]
        position i :  1  2  3  4  5  6  7  8
        pattern    :  A  B  A  B  C  C  B  A
        A[i]       :  1  2  1  2  5  5  4  3
    e.g. A[7] = 4 because P[7] = B and the closest earlier B is P[4];
         A[5] = 5 because C has not appeared before position 5.
"""

from typing import List, Optional, Sequence

from .exact import check_pattern
from .stats import Stats


def build_A(pattern: Sequence, stats: Optional[Stats] = None) -> List[int]:
    """Return the table A of ``pattern`` (see the module docstring for indexing).

    Straightforward version: for each position i, walk backwards from i-1 and
    stop at the first earlier position holding the same symbol.  Walking
    backwards finds the *largest* k immediately.

    Time: O(m^2) in the worst case (all symbols distinct: every walk goes all
    the way back).  Simple on purpose; it is easy to check against the definition.
    """
    check_pattern(pattern)
    m = len(pattern)
    table = []
    for i in range(1, m + 1):                 # i is the paper's 1-based position
        a = i                                 # default: no earlier equal symbol
        for k in range(i - 1, 0, -1):         # k = i-1, i-2, ..., 1 (largest first)
            if stats is not None:
                stats.comparisons += 1
            if pattern[k - 1] == pattern[i - 1]:
                a = k
                break
        table.append(a)
    return table


# The original function is the reference implementation; give it a clear name too.
build_A_straightforward = build_A


def build_A_fast(pattern: Sequence, stats: Optional[Stats] = None) -> List[int]:
    """Table A in one pass with a "last seen position" dictionary.

    Same output as ``build_A`` / ``build_A_straightforward``, with the paper's
    1-based VALUES (see the module docstring for the indexing table).

    Idea: when we reach position i (1-based), the largest earlier k with
    P[k] = P[i] is exactly the last position where that symbol was seen.  So
    keep ``last_seen[symbol] = position`` and update it as we go:

        A[i] = last_seen.get(P[i], i)      # i if the symbol is new
        last_seen[P[i]] = i

    COST.  Two dictionary operations per position (a lookup and a store), 2m
    in total, recorded in ``stats.table_ops``.  This is EXPECTED O(m): Python's
    dict is a hash table whose operations are O(1) on average, assuming the
    symbols hash well and hashing one symbol takes O(1).  It is NOT a
    deterministic worst-case bound: if many symbols collide in the hash table, a
    single operation can take time proportional to the table size, so the worst
    case is not O(m).  (The straightforward version is O(m^2) in the worst case
    but needs no hashing and has no such caveat.)

    UNHASHABLE SYMBOLS.  A dictionary key must be hashable.  If a symbol is not
    (a list, a dict, a set ...), this function silently falls back to
    ``build_A_straightforward``, which only uses ==, so the result is still
    correct and still what ``build_A`` has always returned for such input; the
    cost for that call is O(m^2).  The fallback restarts from scratch, and
    ``stats`` then shows comparisons > 0 and table_ops == 0.

    KNOWN LIMITATION.  The two versions agree only if symbol equality is the
    usual kind: reflexive (x == x) and consistent with hash.  A NaN float used as
    the SAME object twice is the standard counter-example: dictionaries find it by
    identity (so it counts as a repeat) while == says it is different.  The
    parameterized-matching model assumes ordinary symbols, so this is documented
    rather than handled.
    """
    check_pattern(pattern)
    last_seen = {}                         # symbol -> latest 1-based position
    table: List[int] = []
    try:
        for i, symbol in enumerate(pattern, start=1):     # i is the paper's position
            table.append(last_seen.get(symbol, i))        # i itself = "new symbol"
            last_seen[symbol] = i
    except TypeError:                      # unhashable symbol: use the == reference
        return build_A_straightforward(pattern, stats)
    if stats is not None:                  # counted only on success, so a fallback
        stats.table_ops += 2 * len(table)  # run does not leave a misleading count
    return table
