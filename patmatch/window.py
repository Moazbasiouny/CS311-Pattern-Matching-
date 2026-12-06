"""Sliding window of text symbols with a maintained frequency dictionary.

Why it exists (Phase B)
    In the parameterized KMP search, state k means "the last k text symbols
    p-match P[1..k]".  When the next pattern symbol is NEW (A[k+1] = k+1),
    Compare must decide whether the text symbol t_j already occurs among those
    k symbols.  Phase A rescans them (O(k) per call).  Here the k symbols are
    kept in a dictionary  symbol -> how many times it occurs in the window,
    so the question becomes one dictionary lookup.

The window is the text slice  text[start:end]  (0-based, end exclusive).
It only ever changes in two ways, mirroring how the KMP state moves:

    push_right()   add text[end]           -- success transition  k -> k+1
    pop_left()     remove text[start]      -- used repeatedly by shrink_to()
    shrink_to(s)   drop the oldest symbols until s remain
                                           -- failure transition  k -> fail[k]
                                              and the fall-back after a match

The right end only moves forward and the left end only moves forward, so over a
whole search every text symbol is added at most once and removed at most once.

INVARIANT (checked by ``check_invariant``, used heavily in the tests)
    counts == multiset of text[start:end], and no symbol is stored with count 0.

COSTS (be careful what is claimed)
    Each operation does O(1) dictionary work: ``dict`` get / set / delete /
    membership.  For Python's dict this is EXPECTED O(1) (hash table, average
    case, assuming the symbols hash well and hashing a symbol is O(1)).  The
    WORST case for a single operation is O(window size) if many symbols collide
    in the hash table, which a pathological input can in principle cause.
    Total over a search: at most n pushes + n pops + (#Compare calls <= 2n)
    lookups, so expected O(n); not a worst-case guarantee.
    Requirement: symbols must be hashable (the Phase A scan only needed ==).
"""

from typing import Dict, Hashable, Optional, Sequence

from .stats import Stats


class SlidingWindow:
    """The multiset of ``text[start:end]``, updated incrementally."""

    def __init__(self, text: Sequence, position: int = 0,
                 stats: Optional[Stats] = None):
        """Create an EMPTY window sitting at index ``position`` of ``text``."""
        if not 0 <= position <= len(text):
            raise ValueError("position is outside the text")
        self.text = text
        self.start = position
        self.end = position
        self.counts: Dict[Hashable, int] = {}
        self.ops = 0                    # dictionary operations performed so far
        self._stats = stats

    # -- bookkeeping --------------------------------------------------------
    def _tick(self) -> None:
        self.ops += 1
        if self._stats is not None:
            self._stats.window_ops += 1

    def __len__(self) -> int:
        return self.end - self.start

    # -- the three operations ----------------------------------------------
    def push_right(self) -> None:
        """Extend the window by one symbol on the right: add text[end]."""
        if self.end >= len(self.text):
            raise IndexError("window already reaches the end of the text")
        symbol = self.text[self.end]
        self.counts[symbol] = self.counts.get(symbol, 0) + 1
        self.end += 1
        self._tick()

    def pop_left(self) -> None:
        """Drop the oldest symbol: remove text[start]."""
        if self.start >= self.end:
            raise IndexError("window is empty")
        symbol = self.text[self.start]
        remaining = self.counts[symbol] - 1
        if remaining == 0:
            del self.counts[symbol]     # keep "no zero counts" true
        else:
            self.counts[symbol] = remaining
        self.start += 1
        self._tick()

    def shrink_to(self, size: int) -> None:
        """Drop oldest symbols until exactly ``size`` remain (never grows)."""
        if size < 0 or size > len(self):
            raise ValueError("can only shrink to a size between 0 and len(window)")
        while len(self) > size:
            self.pop_left()

    # -- the query Compare needs -------------------------------------------
    def contains(self, symbol: Hashable) -> bool:
        """Does ``symbol`` occur in the window?  One dictionary lookup."""
        self._tick()
        return symbol in self.counts

    # -- self-check (for tests; O(window size), never called by the algorithms)
    def check_invariant(self) -> bool:
        """Recompute the multiset from scratch and compare.  Raises on failure."""
        if not 0 <= self.start <= self.end <= len(self.text):
            raise AssertionError(f"bad window bounds {self.start}..{self.end}")
        expected: Dict[Hashable, int] = {}
        for symbol in self.text[self.start:self.end]:
            expected[symbol] = expected.get(symbol, 0) + 1
        if self.counts != expected:
            raise AssertionError(
                f"window {self.start}..{self.end}: counts {self.counts} "
                f"!= recomputed {expected}")
        return True
