"""Tests for the default mode of the public parameterized KMP functions.

Decision (from the benchmark results): ``kmp_param_failure`` and
``kmp_param_search`` default to ``use_window=False`` (window-free reference
loops); ``use_window=True`` is an explicit opt-in.  These tests pin that down:

    * what the defaults are, and that the flag is keyword-only
    * the default path never touches a SlidingWindow; the opt-in path does
    * the opt-in search builds its failure table with the window version too
    * default, use_window=False, use_window=True, the straightforward references,
      naive_param and the independent oracle all return identical results
    * the symbol requirements differ as documented (hashable only for opt-in)

Every test carries a timeout.
"""

import inspect
import itertools
import random
import unittest
from unittest import mock

import patmatch.parameterized as param_module
from patmatch import (Stats, build_A_fast, kmp_param_failure,
                      kmp_param_failure_straightforward, kmp_param_search,
                      kmp_param_search_straightforward, naive_param)
from patmatch.oracle import find_all_p_matches, param_failure_by_definition
from patmatch.window import SlidingWindow
from tests.timeout_util import time_limit

EMPTY = "pattern must be non-empty"
FUNCS = (kmp_param_failure, kmp_param_search)


def strings(alphabet, min_len, max_len):
    for n in range(min_len, max_len + 1):
        for t in itertools.product(alphabet, repeat=n):
            yield "".join(t)


# ---------------------------------------------------------------------------
class TestSignature(unittest.TestCase):
    def test_use_window_defaults_to_false(self):
        for f in FUNCS:
            param = inspect.signature(f).parameters["use_window"]
            self.assertIs(param.default, False, f.__name__)

    def test_use_window_is_keyword_only(self):
        for f in FUNCS:
            param = inspect.signature(f).parameters["use_window"]
            self.assertEqual(param.kind, inspect.Parameter.KEYWORD_ONLY)
        with self.assertRaises(TypeError):
            kmp_param_search("ABA", "XYXYX", None, None, None, True)       # 6th positional
        with self.assertRaises(TypeError):
            kmp_param_failure("ABA", None, None, True)                      # 4th positional

    def test_other_parameters_unchanged(self):
        self.assertEqual(list(inspect.signature(kmp_param_failure).parameters),
                         ["pattern", "A", "stats", "use_window"])
        self.assertEqual(list(inspect.signature(kmp_param_search).parameters),
                         ["pattern", "text", "fail", "A", "stats", "use_window"])

    def test_all_reference_and_support_functions_still_exported(self):
        import patmatch
        for name in ("kmp_param_failure_straightforward", "kmp_param_search_straightforward",
                     "build_A", "build_A_fast", "build_A_straightforward", "SlidingWindow",
                     "naive_param", "compare"):
            self.assertIn(name, patmatch.__all__)
            self.assertTrue(hasattr(patmatch, name), name)

    def test_build_A_fast_keeps_its_behaviour(self):
        self.assertEqual(build_A_fast("ABABCCBA"), [1, 2, 1, 2, 5, 5, 4, 3])
        s = Stats()
        build_A_fast("ABCDEFGH", s)
        self.assertEqual((s.table_ops, s.comparisons), (16, 0))


# ---------------------------------------------------------------------------
class TestWhichPathRuns(unittest.TestCase):
    def spy_window_class(self):
        created = []

        class Spy(SlidingWindow):
            def __init__(self, *a, **k):
                created.append(1)
                super().__init__(*a, **k)
        return created, Spy

    def spy_compare(self):
        windows = []
        real = param_module.compare

        def spy(A, text, i, j, stats=None, window=None):
            windows.append(window)
            return real(A, text, i, j, stats, window)
        return windows, spy

    def test_default_never_builds_a_window(self):
        for run in (lambda: kmp_param_failure("ABABCCBA"),
                    lambda: kmp_param_search("ABA", "XYXYXZ"),
                    lambda: kmp_param_failure("ABABCCBA", use_window=False),
                    lambda: kmp_param_search("ABA", "XYXYXZ", use_window=False)):
            created, spy_cls = self.spy_window_class()
            with mock.patch.object(param_module, "SlidingWindow", spy_cls):
                run()
            self.assertEqual(created, [])

    def test_opt_in_builds_a_window(self):
        for run in (lambda: kmp_param_failure("ABABCCBA", use_window=True),
                    lambda: kmp_param_search("ABA", "XYXYXZ", use_window=True)):
            created, spy_cls = self.spy_window_class()
            with mock.patch.object(param_module, "SlidingWindow", spy_cls):
                run()
            self.assertGreaterEqual(len(created), 1)

    def test_default_calls_compare_without_a_window(self):
        windows, spy = self.spy_compare()
        with mock.patch.object(param_module, "compare", spy):
            kmp_param_search("ABAB", "XYXYXY")
            kmp_param_failure("ABAB")
        self.assertTrue(windows)
        self.assertTrue(all(w is None for w in windows))

    def test_opt_in_calls_compare_with_a_window(self):
        windows, spy = self.spy_compare()
        with mock.patch.object(param_module, "compare", spy):
            kmp_param_search("ABAB", "XYXYXY", use_window=True)
        self.assertTrue(windows)
        self.assertTrue(all(isinstance(w, SlidingWindow) for w in windows))

    def test_cost_counters_distinguish_the_paths(self):
        pattern = list(range(40))                                  # all distinct: scans are long
        text = [500 + i % 40 for i in range(400)]
        A = build_A_fast(pattern)
        fail = kmp_param_failure(pattern, A)
        default, window = Stats(), Stats()
        a = kmp_param_search(pattern, text, fail, A, default)
        b = kmp_param_search(pattern, text, fail, A, window, use_window=True)
        self.assertEqual(a, b)
        self.assertGreater(default.comparisons, 0)
        self.assertEqual(default.window_ops, 0)
        self.assertEqual(window.comparisons, 0)
        self.assertGreater(window.window_ops, 0)

    def test_opt_in_search_builds_its_failure_table_with_the_window_too(self):
        # regression guard: the inner kmp_param_failure call must be use_window=True,
        # otherwise flipping the default would silently drop the window from fail.
        pattern = list(range(30))
        text = [900 + i % 30 for i in range(300)]
        whole = Stats()
        kmp_param_search(pattern, text, stats=whole, use_window=True)
        part_fail, part_search = Stats(), Stats()
        fail = kmp_param_failure(pattern, stats=part_fail, use_window=True)
        kmp_param_search(pattern, text, fail, stats=part_search, use_window=True)
        self.assertGreater(part_fail.window_ops, 0)
        self.assertEqual(whole.window_ops, part_fail.window_ops + part_search.window_ops)
        self.assertEqual(whole.comparisons, 0)


# ---------------------------------------------------------------------------
class TestAllModesAgree(unittest.TestCase):
    @staticmethod
    def every_answer(pattern, text):
        fail_ref = kmp_param_failure_straightforward(pattern)
        return {
            "default": kmp_param_search(pattern, text),
            "use_window=False": kmp_param_search(pattern, text, use_window=False),
            "use_window=True": kmp_param_search(pattern, text, use_window=True),
            "straightforward": kmp_param_search_straightforward(pattern, text),
            "naive_param": naive_param(pattern, text),
            "default, fail given": kmp_param_search(pattern, text, fail_ref),
            "opt-in, fail given": kmp_param_search(pattern, text, fail_ref, use_window=True),
        }

    def check(self, pattern, text):
        answers = self.every_answer(pattern, text)
        expected = find_all_p_matches(pattern, text)
        for name, got in answers.items():
            self.assertEqual(got, expected, (name, pattern, text))

    @time_limit(240)
    def test_exhaustive_small(self):
        total = 0
        for palpha, (pl, ph), talpha, (tl, th) in (("AB", (1, 5), "XYZ", (0, 6)),
                                                   ("ABC", (1, 4), "XY", (0, 6)),
                                                   ("AB", (1, 4), "AB", (0, 7))):
            texts = list(strings(talpha, tl, th))
            for p in strings(palpha, pl, ph):
                for t in texts:
                    self.check(p, t)
                    total += 1
        self.assertGreater(total, 20000)

    @time_limit(240)
    def test_seeded_random_with_overlaps(self):
        import tests.test_param_search as phase3
        rng = random.Random(20261204)
        overlapping = 0
        for _ in range(2500):
            pattern, text = phase3.TestRandomSeeded.make_case(rng)
            self.check(pattern, text)
            ref = find_all_p_matches(pattern, text)
            overlapping += any(y - x < len(pattern) for x, y in zip(ref, ref[1:]))
        self.assertGreater(overlapping, 30)

    def test_failure_tables_agree_across_modes(self):
        for p in list(strings("AB", 1, 9)) + list(strings("ABC", 1, 6)):
            expected = param_failure_by_definition(p)
            self.assertEqual(kmp_param_failure(p), expected, p)
            self.assertEqual(kmp_param_failure(p, use_window=False), expected, p)
            self.assertEqual(kmp_param_failure(p, use_window=True), expected, p)
            self.assertEqual(kmp_param_failure_straightforward(p), expected, p)

    def test_paper_example_in_every_mode(self):
        for kwargs in ({}, {"use_window": False}, {"use_window": True}):
            self.assertEqual(kmp_param_failure("ABABCCBA", **kwargs), [0, 0, 1, 2, 3, 2, 1, 2, 2])
            self.assertEqual(kmp_param_search("ABABCCBA", "XYXYZZYX", **kwargs), [0])
            self.assertEqual(kmp_param_search("ABA", "XYXYX", **kwargs), [0, 1, 2])   # overlapping

    def test_shapes_and_edges_in_every_mode(self):
        cases = (("AAAA", "QQQQQQ"), ("ABCD", "WXYZWXYZ"), ("ABAB", "XYXYXY"),   # equal/distinct/alternating
                 ("A", "XYZ"), ("AB", ""), ("ABC", "XY"), ("ABA", "XYX"))        # single, empty, longer, same length
        for p, t in cases:
            self.check(p, t)

    @time_limit(60)
    def test_long_inputs_agree(self):
        rng = random.Random(8)
        for _ in range(12):
            text = [rng.randrange(3) for _ in range(6000)]
            pattern = [rng.randrange(3) for _ in range(rng.randint(2, 12))]
            answers = self.every_answer(pattern, text)
            self.assertEqual(len({tuple(v) for v in answers.values()}), 1)
        unit = list(range(7))
        text, pattern = unit * 600, [100 + i for i in range(7)]
        answers = self.every_answer(pattern, text)
        self.assertEqual(len({tuple(v) for v in answers.values()}), 1)
        self.assertEqual(answers["default"], list(range(len(text) - 6)))


# ---------------------------------------------------------------------------
class TestSymbolRequirements(unittest.TestCase):
    PATTERN, TEXT = [[1], [2], [1]], [[5], [6], [5], [6], [5]]

    def test_default_accepts_unhashable_symbols(self):
        self.assertEqual(kmp_param_search(self.PATTERN, self.TEXT), [0, 1, 2])
        self.assertEqual(kmp_param_failure(self.PATTERN), [0, 0, 1, 2])
        self.assertEqual(kmp_param_search(self.PATTERN, self.TEXT, use_window=False), [0, 1, 2])

    def test_opt_in_needs_hashable_symbols(self):
        with self.assertRaises(TypeError):
            kmp_param_search(self.PATTERN, self.TEXT, use_window=True)
        with self.assertRaises(TypeError):
            kmp_param_failure(self.PATTERN, use_window=True)

    def test_hashable_non_string_symbols_work_in_every_mode(self):
        for kwargs in ({}, {"use_window": False}, {"use_window": True}):
            self.assertEqual(kmp_param_search([1, 2, 1], [7, 8, 7, 8, 7], **kwargs), [0, 1, 2])
            self.assertEqual(kmp_param_search([(0, 1), (2, 3)], [(9, 9), (8, 8), (9, 9)], **kwargs), [0, 1])


# ---------------------------------------------------------------------------
class TestDefaultTableAndReferenceIndependence(unittest.TestCase):
    """Default builds A with build_A_fast; the references stay independent of it."""

    def poison(self, name):
        def boom(*a, **k):
            raise AssertionError(name + " must not be used here")
        return mock.patch.object(param_module, name, boom)

    def test_default_uses_the_fast_table_builder(self):
        used = []
        real = param_module.build_A_fast

        def spy(*a, **k):
            used.append(1)
            return real(*a, **k)
        with mock.patch.object(param_module, "build_A_fast", spy), self.poison("build_A"):
            self.assertEqual(kmp_param_search("ABA", "XYXYXZ"), [0, 1, 2])
            self.assertEqual(kmp_param_failure("ABABCCBA"), [0, 0, 1, 2, 3, 2, 1, 2, 2])
        self.assertEqual(len(used), 2)

    def test_default_with_fast_table_still_has_no_window(self):
        created = []

        class Spy(SlidingWindow):
            def __init__(self, *a, **k):
                created.append(1)
                super().__init__(*a, **k)
        with mock.patch.object(param_module, "SlidingWindow", Spy):
            kmp_param_search("ABA", "XYXYXZ")
            kmp_param_failure("ABABCCBA")
            self.assertEqual(created, [])
            kmp_param_search("ABA", "XYXYXZ", use_window=True)
            self.assertGreaterEqual(len(created), 1)

    def test_references_work_with_fast_builder_and_window_poisoned(self):
        # independence: breaking build_A_fast and SlidingWindow must not affect them
        with self.poison("build_A_fast"), self.poison("SlidingWindow"):
            self.assertEqual(kmp_param_search_straightforward("ABA", "XYXYXZ"), [0, 1, 2])
            self.assertEqual(kmp_param_failure_straightforward("ABABCCBA"),
                             [0, 0, 1, 2, 3, 2, 1, 2, 2])
            self.assertEqual(kmp_param_search_straightforward(
                [[1], [2], [1]], [[5], [6], [5], [6], [5]]), [0, 1, 2])

    def test_references_use_the_original_builder_and_count_its_work(self):
        s = Stats()
        kmp_param_search_straightforward("ABCD", "XYZWXYZW", stats=s)
        self.assertEqual(s.window_ops, 0)

    def test_fast_table_fallback_for_unhashable_symbols_in_default_path(self):
        fallbacks = []
        real = param_module.build_A_fast
        import patmatch.prev_table as pt
        real_ref = pt.build_A_straightforward

        def spy_ref(*a, **k):
            fallbacks.append(1)
            return real_ref(*a, **k)
        with mock.patch.object(pt, "build_A_straightforward", spy_ref):
            self.assertEqual(kmp_param_search([[1], [2], [1]], [[5], [6], [5], [6], [5]]),
                             [0, 1, 2])
        self.assertEqual(len(fallbacks), 1)

    def test_default_and_references_agree_exhaustively_small(self):
        for p in strings("ab", 1, 5):
            for t in strings("ab", 0, 7):
                expected = find_all_p_matches(p, t)
                self.assertEqual(kmp_param_search(p, t), expected)
                self.assertEqual(kmp_param_search_straightforward(p, t), expected)
            self.assertEqual(kmp_param_failure(p), kmp_param_failure_straightforward(p))


# ---------------------------------------------------------------------------
class TestValidationInEveryMode(unittest.TestCase):
    MODES = ({}, {"use_window": False}, {"use_window": True})

    def test_empty_pattern(self):
        for kwargs in self.MODES:
            for run in (lambda: kmp_param_failure("", **kwargs),
                        lambda: kmp_param_search("", "ABC", **kwargs),
                        lambda: kmp_param_search([], [], **kwargs)):
                with self.assertRaises(ValueError) as ctx:
                    run()
                self.assertEqual(str(ctx.exception), EMPTY, kwargs)

    def test_wrong_length_tables_are_rejected(self):
        for kwargs in self.MODES:
            with self.assertRaises(ValueError):
                kmp_param_search("ABAB", "XYXY", fail=[0, 0, 1], **kwargs)
            with self.assertRaises(ValueError):
                kmp_param_search("ABAB", "XYXY", A=[1, 2], **kwargs)
            with self.assertRaises(ValueError):
                kmp_param_failure("ABAB", A=[1], **kwargs)

    def test_inputs_are_not_modified(self):
        for kwargs in self.MODES:
            p, t = list("ABAB"), list("XYXYXY")
            p0, t0 = p[:], t[:]
            kmp_param_failure(p, **kwargs)
            kmp_param_search(p, t, **kwargs)
            self.assertEqual((p, t), (p0, t0))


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
