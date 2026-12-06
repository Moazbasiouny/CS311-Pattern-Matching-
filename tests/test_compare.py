"""Phase 2 tests for compare().

Independent oracle: p_match_bijection / p_match_canonical on the two window
slices.  Compare is incremental, so we only call it where its precondition
holds: pattern[:i] p-matches text[j-i:j]  (0-based, i symbols already agreed).
Then compare(A, text, i, j) must equal  pattern[:i+1] ~ text[j-i:j+1].
"""

import itertools
import random
import unittest

from patmatch.oracle import p_match_bijection, p_match_canonical
from patmatch.parameterized import compare
from patmatch.prev_table import build_A
from patmatch.stats import Stats


def all_strings(alphabet, n):
    return ("".join(t) for t in itertools.product(alphabet, repeat=n))


def check_all_positions(test, pattern, text):
    """Compare every legal (i, j) whose precondition holds; return how many."""
    A = build_A(pattern)
    m, n = len(pattern), len(text)
    checked = 0
    for i in range(m):
        for j in range(i, n):
            if not p_match_bijection(pattern[:i], text[j - i:j]):
                continue                       # precondition fails: skip
            expected = p_match_bijection(pattern[:i + 1], text[j - i:j + 1])
            canon = p_match_canonical(pattern[:i + 1], text[j - i:j + 1])
            test.assertEqual(expected, canon)  # the two oracles agree
            test.assertEqual(compare(A, text, i, j), expected,
                             (pattern, text, i, j))
            checked += 1
    return checked


class TestOraclesThemselves(unittest.TestCase):
    def test_known(self):
        for f in (p_match_bijection, p_match_canonical):
            self.assertTrue(f("ABABCCBA", "XYXYZZYX"))
            self.assertTrue(f("ABABCCBA", "BABACCAB"))
            self.assertFalse(f("ABABCCBA", "XYXYZZXX"))   # Z,X reused wrongly
            self.assertFalse(f("AB", "XX"))               # not one-to-one
            self.assertFalse(f("AA", "XY"))               # not a function
            self.assertFalse(f("AB", "XYZ"))              # lengths differ
            self.assertTrue(f("", ""))

    def test_oracles_agree_exhaustively(self):
        for n in range(0, 6):
            for a in all_strings("ABC", n):
                for b in all_strings("XYZ", n):
                    self.assertEqual(p_match_bijection(a, b),
                                     p_match_canonical(a, b))


class TestPaperExample(unittest.TestCase):
    """Pattern ABABCCBA, text XYXYZZYX.  A = [1,2,1,2,5,5,4,3] (paper, 1-based)."""
    P, T = "ABABCCBA", "XYXYZZYX"

    def test_every_step_accepts(self):
        A = build_A(self.P)
        self.assertEqual(A, [1, 2, 1, 2, 5, 5, 4, 3])
        # window starts at text index 0, so j == i for the pair (P[i], T[i])
        for i in range(8):
            self.assertTrue(compare(A, self.T, i, i), f"step {i + 1}")

    def test_worked_cases(self):
        A = build_A(self.P)
        # paper i=3: A[3]=1 (P3=A repeats P1) -> t_3 must equal t_1: X == X
        self.assertTrue(compare(A, self.T, 2, 2))
        # paper i=5: A[5]=5 (C is new) -> t_5=Z must differ from t_1..t_4
        self.assertTrue(compare(A, self.T, 4, 4))
        # paper i=7: A[7]=4 -> t_7 must equal t_{7-7+4}=t_4: Y == Y
        self.assertTrue(compare(A, self.T, 6, 6))

    def test_rejections(self):
        A = build_A(self.P)
        bad = "XYXYZZXX"      # at i=7 needs t_7 == t_4 = Y but t_7 = X
        self.assertTrue(compare(A, bad, 5, 5))
        self.assertFalse(compare(A, bad, 6, 6))
        # new symbol clashes with an old one: P=AB..., text XX
        self.assertFalse(compare(build_A("AB"), "XX", 1, 1))
        # repeated symbol that does not repeat: P=AA, text XY
        self.assertFalse(compare(build_A("AA"), "XY", 1, 1))

    def test_other_window(self):
        # same pattern against a longer text, window starting at index 3
        text = "QQQBABACCABQ"
        A = build_A(self.P)
        start = 3                                  # window = BABACCAB
        for i in range(8):
            self.assertTrue(compare(A, text, i, start + i), f"i={i}")


class TestShapes(unittest.TestCase):
    def test_all_distinct_pattern(self):
        # every Compare is the A[i]=i case (scan); matches iff window all distinct
        P = "ABCDE"
        A = build_A(P)
        self.assertEqual(A, [1, 2, 3, 4, 5])
        self.assertTrue(compare(A, "VWXYZ", 4, 4))
        self.assertFalse(compare(A, "VWXYV", 4, 4))    # last symbol repeats first
        self.assertFalse(compare(A, "VWXZZ", 4, 4))    # repeats its neighbour

    def test_all_equal_pattern(self):
        # every Compare (after the first) is the A[i]!=i case: t_j == t_{j-1}
        P = "AAAA"
        A = build_A(P)
        self.assertTrue(compare(A, "QQQQ", 3, 3))
        self.assertFalse(compare(A, "QQQR", 3, 3))

    def test_first_position_is_always_true(self):
        # i=0: A[0]=1 (new), window has no earlier symbols, nothing to violate
        A = build_A("AB")
        for text in ("X", "XY", "XX"):
            for j in range(len(text)):
                self.assertTrue(compare(A, text, 0, j))

    def test_non_string_symbols(self):
        A = build_A([1, 2, 1])
        self.assertTrue(compare(A, [9, 8, 9], 2, 2))
        self.assertFalse(compare(A, [9, 8, 7], 2, 2))


class TestBruteForceOracle(unittest.TestCase):
    def test_exhaustive_all_windows(self):
        total = 0
        # pattern length m, text length n: every pair over small alphabets,
        # including text shorter or longer than the pattern.
        for m in range(1, 6):
            for n in range(1, 8):
                for p in all_strings("AB", m):
                    for t in all_strings("XY", n):
                        total += check_all_positions(self, p, t)
        for m in range(1, 5):
            for n in range(1, 6):
                for p in all_strings("ABC", m):
                    for t in all_strings("XYZ", n):
                        total += check_all_positions(self, p, t)
        self.assertGreater(total, 100000)
        print(f"\n[exhaustive compare] {total} oracle-checked calls")

    def test_different_window_lengths(self):
        # every window length 1..12 on random data, with planted p-matches so
        # the precondition holds deep into the window.
        rng = random.Random(2024)
        checked = {}
        for length in range(1, 13):
            for _ in range(150):
                sigma = rng.randint(1, min(length, 6))
                pattern = "".join(rng.choice("ABCDEF"[:sigma]) for _ in range(length))
                relabel = dict(zip(sorted(set(pattern)), rng.sample("UVWXYZ", len(set(pattern)))))
                window = "".join(relabel[c] for c in pattern)    # true p-match
                if rng.random() < 0.5:                           # corrupt one symbol
                    k = rng.randrange(length)
                    window = window[:k] + rng.choice("UVWXYZ") + window[k + 1:]
                pad = "".join(rng.choice("UVWXYZ") for _ in range(rng.randint(0, 3)))
                text = pad + window
                checked[length] = checked.get(length, 0) + check_all_positions(self, pattern, text)
        for length in range(1, 13):
            self.assertGreater(checked[length], 0, length)

    def test_random_larger(self):
        rng = random.Random(99)
        for _ in range(500):
            p = "".join(rng.choice("ABCD") for _ in range(rng.randint(1, 15)))
            t = "".join(rng.choice("WXYZ") for _ in range(rng.randint(1, 40)))
            check_all_positions(self, p, t)


class TestArguments(unittest.TestCase):
    def test_bad_positions(self):
        A = build_A("ABC")
        with self.assertRaises(ValueError):
            compare(A, "XYZ", 3, 3)        # i beyond the table
        with self.assertRaises(ValueError):
            compare(A, "XYZ", 0, 3)        # j beyond the text
        with self.assertRaises(ValueError):
            compare(A, "XYZ", 2, 1)        # window would start before text
        with self.assertRaises(ValueError):
            compare(A, "XYZ", -1, 0)


class TestCosts(unittest.TestCase):
    def test_repeat_case_is_one_comparison(self):
        s = Stats()
        compare(build_A("AAAA"), "QQQQ", 3, 3, s)
        self.assertEqual(s.comparisons, 1)

    def test_new_symbol_case_scans_window(self):
        s = Stats()
        compare(build_A("ABCDE"), "VWXYZ", 4, 4, s)
        self.assertEqual(s.comparisons, 4)             # i symbols before it

    def test_new_symbol_stops_at_first_clash(self):
        s = Stats()
        compare(build_A("ABCDE"), "VWXYV", 4, 4, s)    # scans V first -> clash
        self.assertEqual(s.comparisons, 1)


if __name__ == "__main__":
    unittest.main()
