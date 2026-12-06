"""Independent reference implementations used ONLY to check the real ones.

These deliberately use a different technique from the algorithms under test,
so a shared mistake is unlikely.

    exact matching        find_all_overlapping      (built on str.find)
    table A               prev_table_by_definition  (built on str.rfind)
    p-match of 2 strings  p_match_bijection         (two dictionaries)
                          p_match_canonical         (relabel by first appearance)
"""

from typing import Dict, Hashable, List, Sequence

from .exact import check_pattern


def find_all_overlapping(pattern: str, text: str) -> List[int]:
    """All start positions of ``pattern`` in ``text``, overlaps included.

    Uses Python's built-in ``str.find``.  After each hit at ``start`` the next
    search begins at ``start + 1`` (not ``start + len(pattern)``), which is what
    makes overlapping occurrences visible: "AA" occurs at 0, 1, 2 in "AAAA".
    """
    check_pattern(pattern)               # str.find("") would return 0 forever
    positions = []
    start = text.find(pattern)
    while start != -1:
        positions.append(start)
        start = text.find(pattern, start + 1)
    return positions


def prev_table_by_definition(pattern: str) -> List[int]:
    """Table A straight from the definition, using ``str.rfind``.

    A[i] = largest k < i (1-based) with P[k] = P[i], else i.  For position i
    we ask rfind for the last occurrence of P[i] inside P[1..i-1]; rfind returns
    a 0-based index, so the paper position is that index + 1.
    """
    check_pattern(pattern)
    table = []
    for i in range(1, len(pattern) + 1):
        idx = pattern.rfind(pattern[i - 1], 0, i - 1)   # search P[1..i-1] only
        table.append(idx + 1 if idx != -1 else i)
    return table


def p_match_bijection(s1: Sequence, s2: Sequence) -> bool:
    """Do two sequences p-match?  Check the bijection with two dictionaries.

    Walk both strings together; the forward map (s1 -> s2) and the backward map
    (s2 -> s1) must both stay consistent.  Equal lengths are required.
    """
    if len(s1) != len(s2):
        return False
    forward: Dict[Hashable, Hashable] = {}
    backward: Dict[Hashable, Hashable] = {}
    for x, y in zip(s1, s2):
        if forward.setdefault(x, y) != y:
            return False
        if backward.setdefault(y, x) != x:
            return False
    return True


def p_match_canonical(s1: Sequence, s2: Sequence) -> bool:
    """Do two sequences p-match?  Compare canonical relabelings.

    Replace each symbol by the number of distinct symbols seen before its first
    appearance ("first-appearance numbering"); two strings p-match exactly when
    their numberings are identical.  A different idea from the bijection check.
    """
    def canon(s):
        ids = {}
        return [ids.setdefault(c, len(ids)) for c in s]
    return canon(s1) == canon(s2)


def _canon(s: Sequence) -> List[int]:
    """First-appearance numbering: A B A C -> [0, 1, 0, 2]."""
    ids: Dict[Hashable, int] = {}
    return [ids.setdefault(c, len(ids)) for c in s]


def find_all_p_matches(pattern: Sequence, text: Sequence) -> List[int]:
    """All start positions where ``pattern`` p-matches a window of ``text``.

    Brute force by canonical numbering: relabel the pattern and every window
    and compare the numberings.  Different technique from ``naive_param``
    (dictionaries) and from the automaton (Compare).
    """
    check_pattern(pattern)
    m = len(pattern)
    target = _canon(pattern)
    return [s for s in range(len(text) - m + 1)
            if _canon(text[s:s + m]) == target]


def find_all_p_matches_bijection(pattern: Sequence, text: Sequence) -> List[int]:
    """Same answer via ``p_match_bijection`` on every window (second oracle)."""
    check_pattern(pattern)
    m = len(pattern)
    return [s for s in range(len(text) - m + 1)
            if p_match_bijection(pattern, text[s:s + m])]


def param_failure_by_definition(pattern: Sequence) -> List[int]:
    """Parameterized failure table straight from the definition.

    fail[i] = largest l < i with P[1..l] ~ P[i-l+1..i].  Tries every l from
    i-1 down to 0 (l = 0 is the empty match) and tests each with canonical
    numbering.  No failure-chain, no Compare, no table A.
    """
    check_pattern(pattern)
    m = len(pattern)
    fail = [0] * (m + 1)
    for i in range(1, m + 1):
        for l in range(i - 1, -1, -1):
            if _canon(pattern[:l]) == _canon(pattern[i - l:i]):
                fail[i] = l
                break
    return fail


def param_failure_by_bijection(pattern: Sequence) -> List[int]:
    """Same table, testing each candidate l with ``p_match_bijection``."""
    check_pattern(pattern)
    m = len(pattern)
    fail = [0] * (m + 1)
    for i in range(1, m + 1):
        for l in range(i - 1, -1, -1):
            if p_match_bijection(pattern[:l], pattern[i - l:i]):
                fail[i] = l
                break
    return fail
