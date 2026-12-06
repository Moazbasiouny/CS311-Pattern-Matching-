"""Phase 3 tests: naive_param, kmp_param_failure, kmp_param_search.

Independent references (none of them uses Compare, table A or a failure chain):
    find_all_p_matches            canonical (first-appearance) numbering
    find_all_p_matches_bijection  two-dictionary bijection per window
    param_failure_by_definition   largest l < i with P[1..l] ~ P[i-l+1..i],
                                  each l tested by canonical numbering
    param_failure_by_bijection    same, each l tested by the bijection check
Positions are 0-based; add 1 for the paper's numbering.
"""

import itertools
import random
import unittest
from unittest import mock

import patmatch.parameterized as param_module
from patmatch.oracle import (find_all_p_matches, find_all_p_matches_bijection,
                             p_match_bijection, param_failure_by_bijection,
                             param_failure_by_definition)
from patmatch.parameterized import (kmp_param_failure, kmp_param_search,
                                    naive_param)
from patmatch.prev_table import build_A
from patmatch.stats import Stats

EMPTY = "pattern must be non-empty"


def strings(alphabet, min_len, max_len):
    for n in range(min_len, max_len + 1):
        for t in itertools.product(alphabet, repeat=n):
            yield "".join(t)


def check_case(test, pattern, text):
    """Run all algorithms and references on one case; return the answer."""
    ref = find_all_p_matches(pattern, text)
    test.assertEqual(ref, find_all_p_matches_bijection(pattern, text),
                     ("oracles disagree", pattern, text))
    test.assertEqual(naive_param(pattern, text), ref, ("naive", pattern, text))
    test.assertEqual(kmp_param_search(pattern, text), ref, ("kmp", pattern, text))
    return ref


# ---------------------------------------------------------------------------
class TestEmptyPattern(unittest.TestCase):
    def test_all_functions_raise(self):
        for f in (lambda: naive_param("", "ABC"),
                  lambda: kmp_param_failure(""),
                  lambda: kmp_param_search("", "ABC"),
                  lambda: naive_param([], []),
                  lambda: kmp_param_search((), "ABC")):
            with self.assertRaises(ValueError) as ctx:
                f()
            self.assertEqual(str(ctx.exception), EMPTY)


# ---------------------------------------------------------------------------
class TestReferencesThemselves(unittest.TestCase):
    def test_search_references_hand_cases(self):
        for f in (find_all_p_matches, find_all_p_matches_bijection):
            self.assertEqual(f("ABABCCBA", "XYXYZZYX"), [0])
            self.assertEqual(f("ABA", "XYXYX"), [0, 1, 2])
            self.assertEqual(f("AB", "XXYX"), [1, 2])      # XX is not a match
            self.assertEqual(f("AA", "XYZ"), [])
            self.assertEqual(f("A", "XYZ"), [0, 1, 2])

    def test_failure_references_hand_cases(self):
        for f in (param_failure_by_definition, param_failure_by_bijection):
            self.assertEqual(f("A"), [0, 0])
            self.assertEqual(f("AB"), [0, 0, 1])
            self.assertEqual(f("AABB"), [0, 0, 1, 1, 2])
            self.assertEqual(f("ABABCCBA"), [0, 0, 1, 2, 3, 2, 1, 2, 2])

    def test_failure_references_agree(self):
        for p in strings("ABC", 1, 7):
            self.assertEqual(param_failure_by_definition(p),
                             param_failure_by_bijection(p), p)


# ---------------------------------------------------------------------------
class TestFailureTable(unittest.TestCase):
    def test_paper_example(self):
        # hand check of two entries (1-based):
        #   fail[5]: P[1..5]=ABABC.  l=4: ABAB vs BABC  (B->A and B->C) no
        #            l=3: ABA vs ABC no;  l=2: AB vs BC yes  -> 2
        #   fail[8]: P[1..8]=ABABCCBA.  l=7..3 all fail, l=2: AB vs BA yes -> 2
        self.assertEqual(kmp_param_failure("ABABCCBA"),
                         [0, 0, 1, 2, 3, 2, 1, 2, 2])

    def test_special_shapes(self):
        self.assertEqual(kmp_param_failure("A"), [0, 0])
        self.assertEqual(kmp_param_failure("AAAA"), [0, 0, 1, 2, 3])     # all equal
        self.assertEqual(kmp_param_failure("ABCD"), [0, 0, 1, 2, 3])     # all distinct
        self.assertEqual(kmp_param_failure("ABAB"), [0, 0, 1, 2, 3])     # alternating
        self.assertEqual(kmp_param_failure("AABB"), [0, 0, 1, 1, 2])
        self.assertEqual(kmp_param_failure("ABBA"), [0, 0, 1, 1, 2])

    def test_exhaustive_against_both_definitions(self):
        n = 0
        for alphabet, max_len in (("AB", 12), ("ABC", 8), ("ABCD", 6)):
            for p in strings(alphabet, 1, max_len):
                got = kmp_param_failure(p)
                self.assertEqual(got, param_failure_by_definition(p), p)
                self.assertEqual(got, param_failure_by_bijection(p), p)
                n += 1
        self.assertEqual(n, 8190 + 9840 + 5460)
        print(f"\n[failure exhaustive] {n} patterns")

    def test_random_larger_alphabets(self):
        rng = random.Random(3110)
        for _ in range(3000):
            m = rng.randint(1, 30)
            sigma = rng.randint(1, 10)
            p = [rng.randrange(sigma) for _ in range(m)]
            self.assertEqual(kmp_param_failure(p), param_failure_by_definition(p), p)

    def test_structure(self):
        rng = random.Random(8)
        for _ in range(1000):
            p = "".join(rng.choice("ABC") for _ in range(rng.randint(1, 25)))
            fail = kmp_param_failure(p)
            self.assertEqual(len(fail), len(p) + 1)
            self.assertEqual(fail[0], 0)
            self.assertEqual(fail[1], 0)
            for i in range(2, len(p) + 1):
                # any single symbol p-matches any other, so fail >= 1
                self.assertGreaterEqual(fail[i], 1)
                self.assertLess(fail[i], i)
                self.assertLessEqual(fail[i], fail[i - 1] + 1)
                l = fail[i]
                # reported border is a true p-border (bijection) ...
                self.assertTrue(p_match_bijection(p[:l], p[i - l:i]))
                # ... and no longer one exists
                for longer in range(l + 1, i):
                    self.assertFalse(p_match_bijection(p[:longer], p[i - longer:i]))

    def test_precomputed_table_a_is_accepted_and_checked(self):
        p = "ABABCCBA"
        self.assertEqual(kmp_param_failure(p, build_A(p)), kmp_param_failure(p))
        with self.assertRaises(ValueError):
            kmp_param_failure(p, [1, 2, 3])

    def test_fallback_chain_is_exercised(self):
        # patterns where the while-loop falls back more than once
        hits = 0
        for p in strings("ABC", 1, 8):
            s = Stats()
            kmp_param_failure(p, stats=s)
            calls = []
            real = param_module.compare

            def counting(*a, **k):
                calls.append(1)
                return real(*a, **k)
            with mock.patch.object(param_module, "compare", counting):
                kmp_param_failure(p)
            if len(calls) > max(0, len(p) - 1):
                hits += 1
            self.assertLessEqual(len(calls), 2 * max(0, len(p) - 1))
        self.assertGreater(hits, 100)


# ---------------------------------------------------------------------------
class TestKnownCases(unittest.TestCase):
    def test_paper_example(self):
        self.assertEqual(check_case(self, "ABABCCBA", "XYXYZZYX"), [0])
        self.assertEqual(check_case(self, "ABABCCBA", "BABACCAB"), [0])
        self.assertEqual(check_case(self, "ABABCCBA", "XYXYZZXX"), [])
        self.assertEqual(check_case(self, "ABABCCBA", "QXYXYZZYXQ"), [1])

    def test_overlapping_occurrences(self):
        # ABA ~ XYX, YXY, XYX: three occurrences overlapping by 2 symbols
        self.assertEqual(check_case(self, "ABA", "XYXYX"), [0, 1, 2])
        self.assertEqual(check_case(self, "ABAB", "XYXYXY"), [0, 1, 2])
        # AA ~ QQ: overlapping by 1
        self.assertEqual(check_case(self, "AA", "QQQQQ"), [0, 1, 2, 3])
        # ABC ~ any 3 distinct symbols in a row
        self.assertEqual(check_case(self, "ABC", "VWXYZ"), [0, 1, 2])
        # hand-checked: ABAC ~ XYXZ (0), ~ XZXY (2, overlaps 0 by 2), ~ XYXZ (4)
        self.assertEqual(check_case(self, "ABAC", "XYXZXYXZ"), [0, 2, 4])
        # hand-checked: AAB ~ XXY (0), YYX (3), XXZ (5); YYY and XYY are not
        self.assertEqual(check_case(self, "AAB", "XXYYYXXZ"), [0, 3, 5])

    def test_all_equal_pattern(self):
        self.assertEqual(check_case(self, "AAA", "QQQQQQ"), [0, 1, 2, 3])
        self.assertEqual(check_case(self, "AAA", "QQRQQQ"), [3])
        self.assertEqual(check_case(self, "AAA", "XYZ"), [])

    def test_all_distinct_pattern(self):
        self.assertEqual(check_case(self, "ABC", "XXYZZ"), [1])
        self.assertEqual(check_case(self, "ABC", "XYXYX"), [])
        self.assertEqual(check_case(self, "ABCD", "WXYZWXYZ"), [0, 1, 2, 3, 4])

    def test_alternating_pattern(self):
        self.assertEqual(check_case(self, "ABAB", "XYXYXY"), [0, 1, 2])
        # windows XYXX, YXXY, XXYX all reuse a symbol for both A and B or vice versa
        self.assertEqual(check_case(self, "ABAB", "XYXXYX"), [])
        self.assertEqual(check_case(self, "ABAB", "XYXYXX"), [0, 1])
        self.assertEqual(check_case(self, "ABAB", "XXXX"), [])

    def test_text_symbols_may_equal_pattern_symbols(self):
        # same alphabet on both sides: must still use the bijection, not equality
        self.assertEqual(check_case(self, "AB", "BA"), [0])
        self.assertEqual(check_case(self, "AB", "AAB"), [1])

    def test_not_ordinary_equality(self):
        # ordinary KMP would find nothing here; p-matching finds an occurrence
        self.assertEqual(naive_param("ABA", "XYX"), [0])
        self.assertEqual(kmp_param_search("ABA", "XYX"), [0])

    def test_non_string_symbols(self):
        p, t = [1, 2, 1], [7, 8, 7, 8, 7]
        self.assertEqual(naive_param(p, t), [0, 1, 2])
        self.assertEqual(kmp_param_search(p, t), [0, 1, 2])
        self.assertEqual(kmp_param_search((1, 1), (5, 5, 5)), [0, 1])

    def test_inputs_not_modified(self):
        p, t = list("ABAB"), list("XYXYXY")
        p0, t0 = p[:], t[:]
        fail = kmp_param_failure(p)
        kmp_param_search(p, t)
        naive_param(p, t)
        self.assertEqual((p, t), (p0, t0))
        self.assertEqual(fail, kmp_param_failure(p))

    def test_result_type(self):
        r = kmp_param_search("AB", "XYXY")
        self.assertIsInstance(r, list)
        self.assertTrue(all(type(x) is int for x in r))
        self.assertEqual(r, sorted(r))

    def test_precomputed_tables_and_validation(self):
        p, t = "ABAB", "XYXYXY"
        A = build_A(p)
        fail = kmp_param_failure(p, A)
        self.assertEqual(kmp_param_search(p, t, fail, A), [0, 1, 2])
        with self.assertRaises(ValueError):
            kmp_param_search(p, t, fail=[0, 0, 1])
        with self.assertRaises(ValueError):
            kmp_param_search(p, t, A=[1, 2])


# ---------------------------------------------------------------------------
class TestEdgeCases(unittest.TestCase):
    def test_empty_text(self):
        for p in ("A", "AB", "AAA", "ABAB"):
            self.assertEqual(check_case(self, p, ""), [])

    def test_pattern_longer_than_text(self):
        for p, t in (("AB", "X"), ("ABC", "XY"), ("AAAA", "QQQ"), ("ABAB", "XYX")):
            self.assertEqual(check_case(self, p, t), [])

    def test_pattern_same_length_as_text(self):
        self.assertEqual(check_case(self, "ABA", "XYX"), [0])
        self.assertEqual(check_case(self, "ABA", "XYZ"), [])

    def test_single_symbol_pattern_matches_every_position(self):
        for text in ("X", "XYZ", "XXXX", "ABABAB"):
            self.assertEqual(check_case(self, "A", text), list(range(len(text))))
        self.assertEqual(check_case(self, "A", ""), [])

    def test_single_symbol_text(self):
        self.assertEqual(check_case(self, "A", "Z"), [0])
        self.assertEqual(check_case(self, "AB", "Z"), [])


# ---------------------------------------------------------------------------
class TestExhaustive(unittest.TestCase):
    def test_exhaustive_small_alphabets(self):
        total = 0
        # (pattern alphabet, pattern lengths, text alphabet, text lengths)
        plans = (
            ("AB",  (1, 6), "AB",   (0, 10)),   # shared alphabet
            ("AB",  (1, 5), "XYZ",  (0, 7)),    # text has more symbols
            ("ABC", (1, 4), "WXYZ", (0, 5)),
            ("ABC", (1, 5), "XY",   (0, 8)),    # text has FEWER symbols than pattern
            ("ABCD", (1, 4), "ABCD", (0, 5)),
        )
        for palpha, (pl, ph), talpha, (tl, th) in plans:
            texts = list(strings(talpha, tl, th))
            for p in strings(palpha, pl, ph):
                for t in texts:
                    check_case(self, p, t)
                    total += 1
        print(f"\n[search exhaustive] {total} (pattern, text) pairs x 4 implementations/oracles")
        self.assertGreater(total, 700000)


# ---------------------------------------------------------------------------
class TestRandomSeeded(unittest.TestCase):
    @staticmethod
    def make_case(rng):
        m = rng.randint(1, 12)
        sigma = rng.randint(1, 6)
        pattern = [rng.randrange(sigma) for _ in range(m)]
        symbols = list(range(100, 100 + 8))
        text = []
        for _ in range(rng.randint(0, 6)):                       # noise prefix
            text.append(rng.choice(symbols))
        for _ in range(rng.randint(0, 4)):                       # planted copies
            distinct = sorted(set(pattern))
            image = dict(zip(distinct, rng.sample(symbols, len(distinct))))
            copy = [image[c] for c in pattern]
            if rng.random() < 0.3 and copy:                      # near miss
                copy[rng.randrange(len(copy))] = rng.choice(symbols)
            if rng.random() < 0.5 and text:                      # overlap on purpose
                back = rng.randint(1, min(len(text), m))
                text = text[:len(text) - back]
            text.extend(copy)
        for _ in range(rng.randint(0, 4)):
            text.append(rng.choice(symbols))
        return pattern, text

    def test_seeded_with_planted_and_overlapping_occurrences(self):
        rng = random.Random(311_2026)
        overlapping = nonempty = 0
        for _ in range(6000):
            pattern, text = self.make_case(rng)
            ref = find_all_p_matches(pattern, text)
            self.assertEqual(naive_param(pattern, text), ref, (pattern, text))
            self.assertEqual(kmp_param_search(pattern, text), ref, (pattern, text))
            self.assertEqual(find_all_p_matches_bijection(pattern, text), ref)
            m = len(pattern)
            # every reported occurrence is a genuine bijective p-match
            for s in ref:
                self.assertTrue(p_match_bijection(pattern, text[s:s + m]))
            nonempty += bool(ref)
            overlapping += any(b - a < m for a, b in zip(ref, ref[1:]))
        self.assertGreater(nonempty, 1500)
        self.assertGreater(overlapping, 100)
        print(f"\n[random] 6000 cases, {nonempty} with occurrences, "
              f"{overlapping} with overlapping occurrences")

    def test_seeded_longer_texts(self):
        rng = random.Random(42)
        for _ in range(300):
            m = rng.randint(1, 8)
            sigma = rng.randint(1, 4)
            pattern = "".join(rng.choice("ABCD"[:sigma]) for _ in range(m))
            alphabet = "WXYZ"[:rng.randint(1, 4)]
            text = "".join(rng.choice(alphabet) for _ in range(rng.randint(50, 200)))
            check_case(self, pattern, text)

    def test_periodic_texts(self):
        rng = random.Random(7)
        for _ in range(300):
            unit = "".join(rng.choice("XYZ") for _ in range(rng.randint(1, 4)))
            text = unit * rng.randint(1, 12)
            pattern = "".join(rng.choice("AB") for _ in range(rng.randint(1, 8)))
            check_case(self, pattern, text)


# ---------------------------------------------------------------------------
class TestCostCounts(unittest.TestCase):
    def test_compare_call_bounds(self):
        # KMP structure: at most 2n Compare calls in the search, 2(m-1) in the
        # table.  (Calls, not symbol comparisons: see the docstrings.)
        rng = random.Random(1)
        real = param_module.compare
        for _ in range(500):
            m = rng.randint(1, 8)
            n = rng.randint(0, 40)
            p = "".join(rng.choice("ABC") for _ in range(m))
            t = "".join(rng.choice("XYZ") for _ in range(n))
            fail = kmp_param_failure(p)
            calls = []

            def counting(*a, **k):
                calls.append(1)
                return real(*a, **k)
            with mock.patch.object(param_module, "compare", counting):
                kmp_param_search(p, t, fail=fail)
            self.assertLessEqual(len(calls), 2 * n, (p, t))
            self.assertGreaterEqual(len(calls), n)

    def test_naive_never_exceeds_window_count_times_m(self):
        rng = random.Random(2)
        for _ in range(300):
            p = "".join(rng.choice("ABC") for _ in range(rng.randint(1, 8)))
            t = "".join(rng.choice("XYZ") for _ in range(rng.randint(0, 30)))
            s = Stats()
            naive_param(p, t, s)
            self.assertLessEqual(s.comparisons, max(0, len(t) - len(p) + 1) * len(p))

    def test_stats_do_not_change_results(self):
        for p, t in (("ABAB", "XYXYXY"), ("AAB", "XXYYYXXZ")):
            self.assertEqual(naive_param(p, t, Stats()), naive_param(p, t))
            self.assertEqual(kmp_param_search(p, t, stats=Stats()),
                             kmp_param_search(p, t))
            self.assertEqual(kmp_param_failure(p, stats=Stats()),
                             kmp_param_failure(p))

    def test_repeat_heavy_input_is_linear_with_straightforward_compare(self):
        # all-equal pattern + text: every Compare is the O(1) "repeat" case
        n, m = 2000, 50
        s = Stats()
        kmp_param_search("A" * m, "Q" * n, stats=s)
        self.assertLessEqual(s.comparisons, 2 * (n + m))


if __name__ == "__main__":
    unittest.main()
