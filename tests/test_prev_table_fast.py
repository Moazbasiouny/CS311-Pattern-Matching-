"""Tests for build_A_fast (last-seen dictionary) against the reference build_A.

Three-way cross-check everywhere: build_A_fast  vs  build_A_straightforward
vs the independent oracle prev_table_by_definition (str.rfind).

Every test carries a timeout (see _guard_every_test at the bottom).
"""

import itertools
import math
import random
import time
import unittest
from unittest import mock

import patmatch.parameterized as param_module
from patmatch import (build_A, build_A_fast, build_A_straightforward,
                      kmp_param_failure, kmp_param_failure_straightforward,
                      kmp_param_search, kmp_param_search_straightforward)
from patmatch.oracle import find_all_p_matches, prev_table_by_definition
from patmatch.stats import Stats
from tests.timeout_util import time_limit

EMPTY = "pattern must be non-empty"


def strings(alphabet, min_len, max_len):
    for n in range(min_len, max_len + 1):
        for t in itertools.product(alphabet, repeat=n):
            yield "".join(t)


def three_way(test, pattern):
    fast = build_A_fast(pattern)
    test.assertEqual(fast, build_A_straightforward(pattern), pattern)
    test.assertEqual(fast, build_A(pattern), pattern)
    if isinstance(pattern, str):
        test.assertEqual(fast, prev_table_by_definition(pattern), pattern)
    return fast


# ---------------------------------------------------------------------------
class TestPaperExampleAndIndexing(unittest.TestCase):
    def test_paper_table(self):
        # paper (1-based): A[1..8] = 1,2,1,2,5,5,4,3 for ABABCCBA
        self.assertEqual(three_way(self, "ABABCCBA"), [1, 2, 1, 2, 5, 5, 4, 3])

    def test_values_are_one_based_positions_not_shifted(self):
        table = build_A_fast("ABABCCBA")
        paper = {i + 1: v for i, v in enumerate(table)}        # A[1..8]
        self.assertEqual(paper[1], 1)      # first symbol: new, A[1] = 1 (not 0)
        self.assertEqual(paper[5], 5)      # C is new at position 5
        self.assertEqual(paper[7], 4)      # P[7]=B, closest earlier B is P[4]
        self.assertEqual(paper[8], 3)      # P[8]=A, closest earlier A is P[3]
        self.assertTrue(all(type(v) is int and 1 <= v <= i for i, v in paper.items()))

    def test_names_and_aliases(self):
        self.assertIs(build_A_straightforward, build_A)        # reference == original
        self.assertIsNot(build_A_fast, build_A)


# ---------------------------------------------------------------------------
class TestShapes(unittest.TestCase):
    def test_all_distinct(self):
        self.assertEqual(three_way(self, "ABCDEF"), [1, 2, 3, 4, 5, 6])

    def test_all_equal(self):
        self.assertEqual(three_way(self, "AAAAA"), [1, 1, 2, 3, 4])

    def test_alternating(self):
        self.assertEqual(three_way(self, "ABABAB"), [1, 2, 1, 2, 3, 4])

    def test_repeated_symbols_pick_the_closest_earlier_copy(self):
        # not the first copy: the LARGEST k < i
        self.assertEqual(three_way(self, "ABBA"), [1, 2, 2, 1])
        self.assertEqual(three_way(self, "ABAA"), [1, 2, 1, 3])
        self.assertEqual(three_way(self, "AABAAB"), [1, 1, 3, 2, 4, 3])

    def test_single_symbol(self):
        self.assertEqual(three_way(self, "A"), [1])

    def test_two_symbols(self):
        self.assertEqual(three_way(self, "AA"), [1, 1])
        self.assertEqual(three_way(self, "AB"), [1, 2])


# ---------------------------------------------------------------------------
class TestHashableNonStringSymbols(unittest.TestCase):
    def test_ints_tuples_none_frozensets(self):
        for pattern in ([7, 8, 7, 9], (7, 8, 7, 9), [None, 0, None, 0, None],
                        [(0, 1), (2, 3), (0, 1)], [frozenset({1}), frozenset({2}), frozenset({1})],
                        [b"x", b"y", b"x"], list(b"abcab")):
            self.assertEqual(build_A_fast(pattern), build_A_straightforward(pattern), pattern)

    def test_bytes_pattern(self):
        self.assertEqual(build_A_fast(b"abcab"), build_A_straightforward(b"abcab"))
        self.assertEqual(build_A_fast(b"abcab"), [1, 2, 3, 1, 2])

    def test_mixed_hashable_types(self):
        # 1, 1.0 and True are equal AND hash equally: both versions see one symbol
        pattern = [1, "1", 1.0, True, "1", (1,), (1,)]
        self.assertEqual(build_A_fast(pattern), build_A_straightforward(pattern))
        self.assertEqual(build_A_fast(pattern), [1, 2, 1, 3, 2, 6, 6])

    def test_integers_keep_value_not_identity(self):
        big = [10 ** 30, 10 ** 30 + 1, 10 ** 30]            # distinct objects, equal values
        self.assertEqual(build_A_fast(big), [1, 2, 1])
        self.assertEqual(build_A_fast([2 ** 70, 2 ** 70]), [1, 1])

    def test_tuple_and_list_patterns_agree(self):
        self.assertEqual(build_A_fast((1, 2, 1)), build_A_fast([1, 2, 1]))


# ---------------------------------------------------------------------------
class TestUnhashableFallback(unittest.TestCase):
    CASES = ([[1], [2], [1]],
             [{1}, {2}, {1}, {2}],
             [{"a": 1}, {"a": 2}, {"a": 1}],
             [[1], [1], [1]],
             [[1, 2], [3], [1, 2], [3], [1, 2]])

    def test_same_result_as_before(self):
        for pattern in self.CASES:
            self.assertEqual(build_A_fast(pattern), build_A(pattern), pattern)
        self.assertEqual(build_A_fast([[1], [2], [1]]), [1, 2, 1])

    def test_unhashable_symbol_appearing_late(self):
        # dictionary work happens for the hashable prefix, then the fallback restarts
        pattern = [1, 2, 1, [3], 2, [3]]
        self.assertEqual(build_A_fast(pattern), build_A(pattern))
        # position 5 is the symbol 2 whose closest earlier copy is position 2
        self.assertEqual(build_A_fast(pattern), [1, 2, 1, 4, 2, 4])

    def test_unhashable_symbol_first(self):
        pattern = [[0], 1, [0], 1]
        self.assertEqual(build_A_fast(pattern), [1, 2, 1, 2])

    def test_fallback_is_visible_in_stats_and_leaves_no_partial_count(self):
        pattern = [1, 2, 1, [3], 2, [3]]
        s = Stats()
        build_A_fast(pattern, s)
        self.assertEqual(s.table_ops, 0)                    # nothing from the aborted dict pass
        self.assertGreater(s.comparisons, 0)                # the O(m^2) reference ran
        ref = Stats()
        build_A(pattern, ref)
        self.assertEqual(s.comparisons, ref.comparisons)    # exactly the reference's work

    def test_fallback_still_rejects_an_empty_pattern(self):
        with self.assertRaises(ValueError) as ctx:
            build_A_fast([])
        self.assertEqual(str(ctx.exception), EMPTY)

    def test_kmp_unhashable_symbols_default_works_opt_in_raises(self):
        # The default (use_window=False) needs only ==, so unhashable symbols work;
        # the opt-in SlidingWindow needs hashable symbols and raises TypeError.
        pattern, text = [[1], [2], [1]], [[5], [6], [5]]
        self.assertEqual(kmp_param_search_straightforward(pattern, text), [0])
        self.assertEqual(kmp_param_search(pattern, text), [0])                    # default
        self.assertEqual(kmp_param_search(pattern, text, use_window=False), [0])
        self.assertEqual(kmp_param_failure(pattern), kmp_param_failure_straightforward(pattern))
        with self.assertRaises(TypeError):
            kmp_param_search(pattern, text, use_window=True)
        with self.assertRaises(TypeError):
            kmp_param_failure(pattern, use_window=True)


# ---------------------------------------------------------------------------
class TestAgainstReferenceExhaustiveAndRandom(unittest.TestCase):
    @time_limit(120)
    def test_exhaustive(self):
        total = 0
        for alphabet, max_len in (("AB", 12), ("ABC", 8), ("ABCD", 6), ("ABCDE", 5)):
            for p in strings(alphabet, 1, max_len):
                three_way(self, p)
                total += 1
        self.assertEqual(total, 8190 + 9840 + 5460 + 3905)
        print(f"\n[build_A_fast exhaustive] {total} patterns, three-way checked")

    @time_limit(120)
    def test_seeded_random(self):
        rng = random.Random(311_2027)
        for _ in range(8000):
            m = rng.randint(1, 60)
            sigma = rng.randint(1, 30)
            ints = [rng.randrange(sigma) for _ in range(m)]
            self.assertEqual(build_A_fast(ints), build_A_straightforward(ints), ints)
            letters = "".join(chr(97 + x) for x in ints)
            self.assertEqual(build_A_fast(letters), prev_table_by_definition(letters), letters)

    @time_limit(120)
    def test_seeded_random_with_unhashable_mixed_in(self):
        rng = random.Random(4)
        for _ in range(1500):
            m = rng.randint(1, 25)
            pool = [0, 1, 2, [0], [1], "x", (3,)]
            pattern = [rng.choice(pool) for _ in range(m)]
            self.assertEqual(build_A_fast(pattern), build_A_straightforward(pattern), pattern)

    def test_table_properties(self):
        rng = random.Random(6)
        for _ in range(500):
            p = "".join(rng.choice("ABC") for _ in range(rng.randint(1, 30)))
            table = build_A_fast(p)
            self.assertEqual(len(table), len(p))
            for i, a in enumerate(table, start=1):
                self.assertTrue(1 <= a <= i)
                if a == i:
                    self.assertNotIn(p[i - 1], p[:i - 1])
                else:
                    self.assertEqual(p[a - 1], p[i - 1])
                    self.assertNotIn(p[i - 1], p[a:i - 1])      # nothing closer

    def test_input_unchanged_and_fresh_list_each_call(self):
        p = ["A", "B", "A"]
        before = p[:]
        t1, t2 = build_A_fast(p), build_A_fast(p)
        self.assertEqual(p, before)
        self.assertIsNot(t1, t2)
        t1.append(99)
        self.assertEqual(build_A_fast(p), [1, 2, 1])


# ---------------------------------------------------------------------------
class TestEdgeCases(unittest.TestCase):
    def test_empty_pattern(self):
        for empty in ("", [], (), b""):
            with self.assertRaises(ValueError) as ctx:
                build_A_fast(empty)
            self.assertEqual(str(ctx.exception), EMPTY)

    def test_long_pattern_with_one_symbol(self):
        self.assertEqual(build_A_fast("A" * 1000), [1] + list(range(1, 1000)))

    def test_nan_is_a_documented_divergence(self):
        # Documented limitation: x != x breaks the "dict == ==" assumption.
        nan = float("nan")
        self.assertEqual(build_A_straightforward([nan, nan]), [1, 2])   # == says different
        self.assertEqual(build_A_fast([nan, nan]), [1, 1])              # dict finds it by identity
        # two DIFFERENT nan objects: both versions agree (no identity, == False)
        self.assertEqual(build_A_fast([float("nan"), float("nan")]), [1, 2])


# ---------------------------------------------------------------------------
class TestCost(unittest.TestCase):
    def test_two_dictionary_operations_per_position_no_comparisons(self):
        for pattern in ("A", "ABCDEFGH", "AAAAAAAA", "ABABABAB", "ABABCCBA"):
            s = Stats()
            build_A_fast(pattern, s)
            self.assertEqual(s.table_ops, 2 * len(pattern), pattern)
            self.assertEqual(s.comparisons, 0, pattern)
            self.assertEqual(s.window_ops, 0, pattern)

    def test_reference_is_quadratic_fast_is_linear_by_counts(self):
        for m in (100, 200, 400):
            pattern = list(range(m))                           # all distinct: reference worst case
            ref, fast = Stats(), Stats()
            build_A_straightforward(pattern, ref)
            build_A_fast(pattern, fast)
            self.assertEqual(ref.comparisons, m * (m - 1) // 2)
            self.assertEqual(fast.table_ops, 2 * m)
        self.assertEqual(Stats().table_ops, 0)

    def test_counts_do_not_change_results(self):
        for p in ("ABABCCBA", "AAAA"):
            self.assertEqual(build_A_fast(p, Stats()), build_A_fast(p))

    @time_limit(30)
    def test_large_patterns_finish_quickly(self):
        # sanity bound only (the reference would need ~5e9 comparisons here)
        pattern = list(range(100000))
        start = time.perf_counter()
        table = build_A_fast(pattern)
        self.assertEqual(table, list(range(1, 100001)))
        self.assertLess(time.perf_counter() - start, 5.0)
        pattern = [i % 7 for i in range(200000)]
        # period 7: A[i] = i - 7 for every i > 7, so the last three are i = 199998..200000
        self.assertEqual(build_A_fast(pattern)[-3:], [199991, 199992, 199993])
        self.assertEqual(build_A_fast(pattern)[:9], [1, 2, 3, 4, 5, 6, 7, 1, 2])


# ---------------------------------------------------------------------------
class TestIntegrationWithKMP(unittest.TestCase):
    def spies(self):
        calls = {"fast": 0, "ref": 0}
        real_fast, real_ref = param_module.build_A_fast, param_module.build_A

        def fast(*a, **k):
            calls["fast"] += 1
            return real_fast(*a, **k)

        def ref(*a, **k):
            calls["ref"] += 1
            return real_ref(*a, **k)
        return calls, fast, ref

    def test_opt_in_functions_use_the_fast_table(self):
        for run in (lambda: kmp_param_failure("ABABCCBA", use_window=True),
                    lambda: kmp_param_search("ABA", "XYXYXZ", use_window=True)):
            calls, fast, ref = self.spies()
            with mock.patch.object(param_module, "build_A_fast", fast), \
                    mock.patch.object(param_module, "build_A", ref):
                run()
            self.assertGreaterEqual(calls["fast"], 1)
            self.assertEqual(calls["ref"], 0)

    def test_search_builds_the_table_once_even_when_it_builds_fail(self):
        calls, fast, ref = self.spies()
        with mock.patch.object(param_module, "build_A_fast", fast), \
                mock.patch.object(param_module, "build_A", ref):
            kmp_param_search("ABAB", "XYXYXY", use_window=True)
        self.assertEqual(calls["fast"], 1)
        self.assertEqual(calls["ref"], 0)

    def test_straightforward_functions_keep_the_reference_table(self):
        # the _straightforward references ALWAYS use build_A and never build_A_fast
        for run in (lambda: kmp_param_failure_straightforward("ABABCCBA"),
                    lambda: kmp_param_search_straightforward("ABA", "XYXYXZ")):
            calls, fast, ref = self.spies()
            with mock.patch.object(param_module, "build_A_fast", fast), \
                    mock.patch.object(param_module, "build_A", ref):
                run()
            self.assertEqual(calls["fast"], 0)
            self.assertGreaterEqual(calls["ref"], 1)

    def test_default_and_window_free_paths_use_the_fast_table(self):
        # DEFAULT and explicit use_window=False build A with build_A_fast (once), not build_A
        for run in (lambda: kmp_param_failure("ABABCCBA", use_window=False),
                    lambda: kmp_param_search("ABA", "XYXYXZ", use_window=False),
                    lambda: kmp_param_failure("ABABCCBA"),
                    lambda: kmp_param_search("ABA", "XYXYXZ"),
                    lambda: kmp_param_search("ABAB", "XYXYXY")):   # also builds fail
            calls, fast, ref = self.spies()
            with mock.patch.object(param_module, "build_A_fast", fast), \
                    mock.patch.object(param_module, "build_A", ref):
                run()
            self.assertEqual(calls["fast"], 1)
            self.assertEqual(calls["ref"], 0)

    def test_supplied_table_is_not_rebuilt(self):
        A = build_A_fast("ABAB")
        for kwargs in ({}, {"use_window": True}):
            calls, fast, ref = self.spies()
            with mock.patch.object(param_module, "build_A_fast", fast), \
                    mock.patch.object(param_module, "build_A", ref):
                kmp_param_search("ABAB", "XYXYXY", A=A, **kwargs)
                kmp_param_failure("ABAB", A, **kwargs)
            self.assertEqual((calls["fast"], calls["ref"]), (0, 0))

    @time_limit(120)
    def test_search_results_identical_whichever_table_feeds_them(self):
        rng = random.Random(11)
        for _ in range(1500):
            m = rng.randint(1, 10)
            pattern = [rng.randrange(rng.randint(1, 5)) for _ in range(m)]
            text = [rng.randrange(4) for _ in range(rng.randint(0, 40))]
            expected = find_all_p_matches(pattern, text)
            for table in (build_A_fast(pattern), build_A_straightforward(pattern)):
                for use_window in (False, True):                  # default path and opt-in path
                    self.assertEqual(kmp_param_search(pattern, text, A=table,
                                                      use_window=use_window), expected)
                    self.assertEqual(kmp_param_failure(pattern, table, use_window=use_window),
                                     kmp_param_failure_straightforward(pattern, table))
                self.assertEqual(kmp_param_search(pattern, text, A=table), expected)   # default
                self.assertEqual(kmp_param_search_straightforward(pattern, text, A=table), expected)

    def test_opt_in_search_has_no_scans_at_all(self):
        pattern = list(range(300))                              # all distinct
        text = [1000 + (i % 300) for i in range(3000)]
        fast, ref = Stats(), Stats()
        kmp_param_search(pattern, text, stats=fast, use_window=True)   # builds table + fail itself
        kmp_param_search(pattern, text, stats=ref)                     # default path
        self.assertEqual(fast.comparisons, 0)                   # no window scans, no scans in fail
        self.assertEqual(fast.table_ops, 0)                     # (implicit A build is not recorded)
        self.assertGreater(fast.window_ops, 0)
        self.assertEqual(ref.window_ops, 0)                     # the default path never uses a window
        self.assertGreater(ref.comparisons, 300 * 299 // 2)     # it scans the windows instead


# ---------------------------------------------------------------------------
def _guard_every_test(default_seconds=60):
    """Give every test in this module a timeout (tests with their own keep it)."""
    for obj in list(globals().values()):
        if isinstance(obj, type) and issubclass(obj, unittest.TestCase) \
                and obj.__module__ == __name__:
            for name, fn in list(vars(obj).items()):
                if name.startswith("test_") and not getattr(fn, "_guarded", False):
                    setattr(obj, name, time_limit(default_seconds)(fn))


_guard_every_test()


if __name__ == "__main__":
    unittest.main()
