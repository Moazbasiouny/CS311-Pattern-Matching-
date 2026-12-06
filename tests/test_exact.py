"""Phase 1 tests: naive_exact, kmp_failure, kmp_search and the str.find reference.

Run from the project root:   python -m unittest discover -v

Strategy
--------
1. Hand-computed answers (small cases a student can verify on paper).
2. The failure table is compared with the *definition* of delta_f, computed by
   brute force, on every short string.
3. Both algorithms are compared with the independent str.find reference on
   *all* small inputs (exhaustive) and on seeded random inputs.
4. Comparison counters check the complexity claims (nm vs. 2n).
"""

import itertools
import random
import unittest

from patmatch import Stats, kmp_failure, kmp_search, naive_exact
from patmatch.oracle import find_all_overlapping

EMPTY_MSG = "pattern must be non-empty"

# Filled in by the exhaustive/random tests so a runner can report how many
# individual inputs were checked (each unittest "test" covers many inputs).
CASE_COUNTS = {}


def all_strings(alphabet, min_len, max_len):
    """Every string over ``alphabet`` with min_len <= length <= max_len."""
    for length in range(min_len, max_len + 1):
        for chars in itertools.product(alphabet, repeat=length):
            yield "".join(chars)


def border_by_definition(prefix):
    """delta_f straight from the definition: length of the longest proper
    prefix of ``prefix`` that is also a suffix of it (slow but obviously right)."""
    n = len(prefix)
    return max(k for k in range(n) if prefix[:k] == prefix[n - k:])


class TestEmptyPattern(unittest.TestCase):
    """Every algorithm must reject an empty pattern with the agreed message."""

    def assert_rejects(self, func, *args):
        with self.assertRaises(ValueError) as ctx:
            func(*args)
        self.assertEqual(str(ctx.exception), EMPTY_MSG)

    def test_naive_exact(self):
        for text in ("", "ABC"):
            self.assert_rejects(naive_exact, "", text)

    def test_kmp_failure(self):
        self.assert_rejects(kmp_failure, "")

    def test_kmp_search(self):
        for text in ("", "ABC"):
            self.assert_rejects(kmp_search, "", text)

    def test_reference(self):
        self.assert_rejects(find_all_overlapping, "", "ABC")

    def test_empty_list_and_tuple_patterns(self):
        for empty in ([], ()):
            self.assert_rejects(naive_exact, empty, [1, 2])
            self.assert_rejects(kmp_failure, empty)
            self.assert_rejects(kmp_search, empty, [1, 2])


class TestFailureTable(unittest.TestCase):
    """kmp_failure: fail[i] must equal delta_f(i) for i = 1..m."""

    def test_hand_computed_tables(self):
        # index 0 is unused (always 0); index i holds delta_f(i)
        expected = {
            "A":        [0, 0],
            "ABCD":     [0, 0, 0, 0, 0],
            "AAAA":     [0, 0, 1, 2, 3],
            "ABAB":     [0, 0, 0, 1, 2],          # the slide-6 example
            "AABAAB":   [0, 0, 1, 0, 1, 2, 3],
            "ABACABAB": [0, 0, 0, 1, 0, 1, 2, 3, 2],
        }
        for pattern, table in expected.items():
            with self.subTest(pattern=pattern):
                self.assertEqual(kmp_failure(pattern), table)

    def test_slide6_values(self):
        fail = kmp_failure("ABAB")
        self.assertEqual([fail[i] for i in (1, 2, 3, 4)], [0, 0, 1, 2])

    def test_matches_definition_exhaustively(self):
        """All strings up to length 8 over {a,b} and up to length 6 over {a,b,c}."""
        checked = 0
        for alphabet, max_len in (("ab", 8), ("abc", 6)):
            for pattern in all_strings(alphabet, 1, max_len):
                table = kmp_failure(pattern)
                for i in range(1, len(pattern) + 1):
                    self.assertEqual(table[i], border_by_definition(pattern[:i]),
                                     msg=f"pattern={pattern!r}, i={i}")
                checked += 1
        CASE_COUNTS["failure table: patterns checked vs definition"] = checked

    def test_structural_properties(self):
        for pattern in all_strings("ab", 1, 7):
            table = kmp_failure(pattern)
            self.assertEqual(len(table), len(pattern) + 1)
            self.assertEqual(table[0], 0)
            self.assertEqual(table[1], 0)
            for i in range(1, len(pattern) + 1):
                self.assertLess(table[i], i)          # proper prefix
                self.assertGreaterEqual(table[i], 0)

    def test_construction_comparison_bound(self):
        """Building the table needs at most 2(m-1) comparisons (and 0 for m=1)."""
        rng = random.Random(1)
        patterns = ["A", "AB", "A" * 40 + "B", "AB" * 20, "ABC" * 10]
        patterns += ["".join(rng.choice("ab") for _ in range(rng.randint(1, 60)))
                     for _ in range(300)]
        for pattern in patterns:
            stats = Stats()
            kmp_failure(pattern, stats)
            self.assertLessEqual(stats.comparisons, 2 * (len(pattern) - 1),
                                 msg=f"pattern={pattern!r}")

    def test_input_not_modified(self):
        pattern = ["A", "B", "A"]
        kmp_failure(pattern)
        self.assertEqual(pattern, ["A", "B", "A"])


class TestReferenceItself(unittest.TestCase):
    """The reference must be right before we trust it to judge the others."""

    def test_hand_computed(self):
        self.assertEqual(find_all_overlapping("AAA", "AAAAA"), [0, 1, 2])
        self.assertEqual(find_all_overlapping("ABA", "ABABA"), [0, 2])
        self.assertEqual(find_all_overlapping("ABAB", "ABABABBABAB"), [0, 2, 7])
        self.assertEqual(find_all_overlapping("B", "ABCB"), [1, 3])
        self.assertEqual(find_all_overlapping("XYZ", "ABC"), [])
        self.assertEqual(find_all_overlapping("ABCD", "ABC"), [])
        self.assertEqual(find_all_overlapping("A", ""), [])


class TestSearchKnownCases(unittest.TestCase):
    """Small cases with answers worked out by hand (0-based start indices)."""

    CASES = [
        # (pattern, text, expected, description)
        ("ABAB", "ABABABBABAB", [0, 2, 7], "overlapping occurrences"),
        ("AAA", "AAAAA", [0, 1, 2], "all-equal symbols, heavy overlap"),
        ("ABA", "ABABA", [0, 2], "overlap by one symbol"),
        ("B", "ABCB", [1, 3], "single-symbol pattern"),
        ("A", "AAAA", [0, 1, 2, 3], "single symbol, every position"),
        ("ABC", "ABC", [0], "pattern equals text"),
        ("AB", "ABXX", [0], "match at the start"),
        ("AB", "XXAB", [2], "match at the very end"),
        ("AB", "XYZ", [], "no occurrence"),
        ("ABCD", "ABC", [], "pattern longer than text"),
        ("A", "", [], "empty text"),
        ("ABCD", "", [], "longer pattern, empty text"),
        ("ABCD", "XABCDABCDY", [1, 5], "all-distinct symbols"),
        ("ABAC", "ABABABAC", [4], "partial matches then success"),
        ("AABAAB", "AABAABAABAAB", [0, 3, 6], "repeated symbols"),
    ]

    def test_all_algorithms_on_known_cases(self):
        for pattern, text, expected, why in self.CASES:
            with self.subTest(why=why, pattern=pattern, text=text):
                self.assertEqual(naive_exact(pattern, text), expected)
                self.assertEqual(kmp_search(pattern, text), expected)
                self.assertEqual(kmp_search(pattern, text, kmp_failure(pattern)),
                                 expected)

    def test_result_is_sorted_list_of_ints(self):
        result = kmp_search("AA", "AAAAAA")
        self.assertIsInstance(result, list)
        self.assertEqual(result, sorted(result))
        self.assertTrue(all(isinstance(x, int) for x in result))

    def test_inputs_are_not_modified(self):
        pattern, text = ["A", "B"], ["A", "B", "A", "B"]
        fail = kmp_failure(pattern)
        fail_copy = list(fail)
        naive_exact(pattern, text)
        kmp_search(pattern, text, fail)
        self.assertEqual(pattern, ["A", "B"])
        self.assertEqual(text, ["A", "B", "A", "B"])
        self.assertEqual(fail, fail_copy)

    def test_works_on_lists_and_tuples(self):
        # symbols 0,1,2 stand for a,b,c so we can still use the str reference
        as_str = lambda seq: "".join("abc"[x] for x in seq)
        pattern, text = [0, 1, 0], [0, 1, 0, 1, 0, 2, 0, 1, 0]
        expected = find_all_overlapping(as_str(pattern), as_str(text))
        self.assertEqual(expected, [0, 2, 6])
        for p, t in ((pattern, text), (tuple(pattern), tuple(text))):
            self.assertEqual(naive_exact(p, t), expected)
            self.assertEqual(kmp_search(p, t), expected)

    def test_wrong_length_failure_table_rejected(self):
        for bad in ([], [0], [0, 0, 0, 0, 0]):          # pattern "AB" needs length 3
            with self.assertRaises(ValueError):
                kmp_search("AB", "ABAB", bad)

    def test_stats_do_not_change_results(self):
        for pattern, text, expected, _ in self.CASES:
            self.assertEqual(naive_exact(pattern, text, Stats()), expected)
            self.assertEqual(kmp_search(pattern, text, stats=Stats()), expected)


class TestCrossCheckAgainstReference(unittest.TestCase):
    """naive_exact and kmp_search must agree with str.find on every input."""

    @staticmethod
    def first_disagreement(patterns, texts):
        """Return (checked, None) or (checked, description of first mismatch)."""
        checked = 0
        for pattern in patterns:
            fail = kmp_failure(pattern)
            for text in texts:
                expected = find_all_overlapping(pattern, text)
                if naive_exact(pattern, text) != expected:
                    return checked, f"naive_exact: P={pattern!r} T={text!r}"
                if kmp_search(pattern, text) != expected:
                    return checked, f"kmp_search: P={pattern!r} T={text!r}"
                if kmp_search(pattern, text, fail) != expected:
                    return checked, f"kmp_search(fail): P={pattern!r} T={text!r}"
                checked += 1
        return checked, None

    def test_exhaustive_ternary(self):
        """Every pattern of length 1-4 against every text of length 0-7 over {a,b,c}."""
        patterns = list(all_strings("abc", 1, 4))
        texts = list(all_strings("abc", 0, 7))
        checked, problem = self.first_disagreement(patterns, texts)
        CASE_COUNTS["exhaustive ternary (pattern,text) pairs"] = checked
        self.assertIsNone(problem)
        self.assertEqual(checked, len(patterns) * len(texts))

    def test_exhaustive_binary(self):
        """Every pattern of length 1-5 against every text of length 0-11 over {a,b}."""
        patterns = list(all_strings("ab", 1, 5))
        texts = list(all_strings("ab", 0, 11))
        checked, problem = self.first_disagreement(patterns, texts)
        CASE_COUNTS["exhaustive binary (pattern,text) pairs"] = checked
        self.assertIsNone(problem)
        self.assertEqual(checked, len(patterns) * len(texts))

    def test_random_with_planted_occurrences(self):
        rng = random.Random(20241203)            # fixed seed: reproducible
        cases, total_hits, overlapping_cases = 0, 0, 0
        for _ in range(3000):
            k = rng.randint(2, 6)
            alphabet = "abcdef"[:k]
            m = rng.randint(1, 10)
            n = rng.randint(0, 120)
            pattern = "".join(rng.choice(alphabet) for _ in range(m))
            text = [rng.choice(alphabet) for _ in range(n)]
            if n >= m and rng.random() < 0.6:    # plant some copies of the pattern
                for _ in range(rng.randint(1, 4)):
                    s = rng.randint(0, n - m)
                    text[s:s + m] = pattern
            text = "".join(text)
            expected = find_all_overlapping(pattern, text)
            self.assertEqual(naive_exact(pattern, text), expected)
            self.assertEqual(kmp_search(pattern, text), expected)
            cases += 1
            total_hits += len(expected)
            if any(b - a < m for a, b in zip(expected, expected[1:])):
                overlapping_cases += 1
        CASE_COUNTS["random cases"] = cases
        CASE_COUNTS["random cases containing overlapping occurrences"] = overlapping_cases
        # Guard against a vacuous test: matches (and overlaps) really occurred.
        self.assertGreater(total_hits, 500)
        self.assertGreater(overlapping_cases, 20)


class TestComparisonCounts(unittest.TestCase):
    """The counters back up the complexity claims."""

    def test_naive_worst_case_is_exactly_n_times_m_shape(self):
        # text A^n, pattern A^(m-1)B: m comparisons at each of n-m+1 alignments
        for n, m in ((100, 10), (60, 6), (30, 30), (50, 1)):
            text, pattern = "A" * n, "A" * (m - 1) + "B"
            stats = Stats()
            self.assertEqual(naive_exact(pattern, text, stats), [])
            self.assertEqual(stats.comparisons, (n - m + 1) * m)

    def test_naive_best_case_is_one_comparison_per_alignment(self):
        n, m = 100, 10
        stats = Stats()
        naive_exact("B" * m, "A" * n, stats)
        self.assertEqual(stats.comparisons, n - m + 1)

    def test_naive_never_exceeds_n_times_m(self):
        rng = random.Random(3)
        for _ in range(300):
            m, n = rng.randint(1, 8), rng.randint(0, 80)
            pattern = "".join(rng.choice("ab") for _ in range(m))
            text = "".join(rng.choice("ab") for _ in range(n))
            stats = Stats()
            naive_exact(pattern, text, stats)
            self.assertLessEqual(stats.comparisons, max(0, n - m + 1) * m)

    def test_kmp_search_at_most_2n_comparisons(self):
        """With the table precomputed, search uses between n and 2n comparisons."""
        rng = random.Random(4)
        cases = [("A" * 9 + "B", "A" * 200),           # naive's worst case
                 ("AAAAA", "A" * 50),                  # many overlapping matches
                 ("ABAB", "ABAB" * 30),
                 ("AB", "")]
        for _ in range(500):
            m, n = rng.randint(1, 10), rng.randint(0, 150)
            cases.append(("".join(rng.choice("ab") for _ in range(m)),
                          "".join(rng.choice("ab") for _ in range(n))))
        for pattern, text in cases:
            stats = Stats()
            kmp_search(pattern, text, kmp_failure(pattern), stats)
            n = len(text)
            self.assertLessEqual(stats.comparisons, 2 * n,
                                 msg=f"P={pattern!r}, n={n}")
            self.assertGreaterEqual(stats.comparisons, n)   # >= 1 per text symbol

    def test_kmp_beats_naive_on_periodic_text(self):
        n, m = 1000, 50
        text, pattern = "A" * n, "A" * (m - 1) + "B"
        naive_stats, kmp_stats = Stats(), Stats()
        naive_exact(pattern, text, naive_stats)
        kmp_search(pattern, text, kmp_failure(pattern), kmp_stats)
        self.assertEqual(naive_stats.comparisons, (n - m + 1) * m)
        self.assertLessEqual(kmp_stats.comparisons, 2 * n)
        self.assertGreater(naive_stats.comparisons, 10 * kmp_stats.comparisons)

    def test_search_counts_construction_only_when_table_not_given(self):
        pattern, text = "ABAB", "ABABABAB"
        with_table, without_table = Stats(), Stats()
        fail = kmp_failure(pattern)
        kmp_search(pattern, text, fail, with_table)
        kmp_search(pattern, text, stats=without_table)
        build = Stats()
        kmp_failure(pattern, build)
        self.assertEqual(without_table.comparisons,
                         with_table.comparisons + build.comparisons)


if __name__ == "__main__":
    unittest.main()
