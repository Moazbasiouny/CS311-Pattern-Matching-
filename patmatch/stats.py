"""A tiny helper for counting symbol comparisons.

Timing Python code is noisy, so the algorithms can optionally count how many
times they compare two symbols.  Pass a ``Stats`` object to a function and read
``stats.comparisons`` afterwards.  If you pass nothing, nothing is counted.
"""

from dataclasses import dataclass


@dataclass
class Stats:
    """Counts the work an algorithm does.

    comparisons : times two symbols were compared with == (scans, Compare's
                  "repeat" case, naive matching, KMP of Phase 1).
    window_ops  : dictionary operations of the Phase B SlidingWindow
                  (adds, removes, lookups).  A lookup replaces a scan, so it is
                  counted here and NOT in ``comparisons``.
    table_ops   : dictionary operations of ``build_A_fast`` (one lookup and one
                  store per pattern position).
    """

    comparisons: int = 0
    window_ops: int = 0
    table_ops: int = 0
