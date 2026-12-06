"""Phase 2 tests for build_A (table A).  Independent oracle: str.rfind."""

import itertools
import random
import unittest

from patmatch.oracle import prev_table_by_definition
from patmatch.prev_table import build_A
from patmatch.stats import Stats


def all_strings(alphabet, min_len, max_len):
    for n in range(min_len, max_len + 1):
        for t in itertools.product(alphabet, repeat=n):
            yield "".join(t)


class TestPaperExample(unittest.TestCase):
    def test_paper_table(self):
        # Paper (1-based): A[1..8] = 1,2,1,2,5,5,4,3 for ABABCCBA
        self.assertEqual(build_A("ABABCCBA"), [1, 2, 1, 2, 5, 5, 4, 3])

    def test_one_based_reading(self):
        table = build_A("ABABCCBA")
        paper = {i + 1: v for i, v in enumerate(table)}   # A[1..8]
        self.assertEqual(paper[1], 1)   # first symbol: always new
        self.assertEqual(paper[3], 1)   # P[3]=A, last earlier A is P[1]
        self.assertEqual(paper[5], 5)   # C is new at 5
        self.assertEqual(paper[6], 5)   # P[6]=C, earlier C at 5
        self.assertEqual(paper[7], 4)   # P[7]=B, earlier B at 4 (not 2)
        self.assertEqual(paper[8], 3)   # P[8]=A, earlier A at 3 (not 1)


class TestSpecialShapes(unittest.TestCase):
    def test_single_symbol(self):
        self.assertEqual(build_A("A"), [1])

    def test_all_distinct(self):
        # every symbol is new: A[i] = i
        self.assertEqual(build_A("ABCDEF"), [1, 2, 3, 4, 5, 6])

    def test_all_equal(self):
        # every symbol repeats the one just before it: A[i] = i-1 for i>=2
        self.assertEqual(build_A("AAAAA"), [1, 1, 2, 3, 4])

    def test_alternating(self):
        self.assertEqual(build_A("ABABAB"), [1, 2, 1, 2, 3, 4])

    def test_non_string_sequence(self):
        self.assertEqual(build_A([7, 8, 7, 9]), [1, 2, 1, 4])

    def test_empty_pattern(self):
        with self.assertRaises(ValueError) as ctx:
            build_A("")
        self.assertEqual(str(ctx.exception), "pattern must be non-empty")


class TestAgainstOracle(unittest.TestCase):
    def test_exhaustive_small(self):
        count = 0
        for alphabet, max_len in (("AB", 10), ("ABC", 7), ("ABCD", 5)):
            for p in all_strings(alphabet, 1, max_len):
                self.assertEqual(build_A(p), prev_table_by_definition(p), p)
                count += 1
        self.assertEqual(count, 2046 + 3279 + 1364)

    def test_random(self):
        rng = random.Random(311)
        for _ in range(3000):
            m = rng.randint(1, 40)
            sigma = rng.randint(1, 12)
            p = "".join(rng.choice("ABCDEFGHIJKL"[:sigma]) for _ in range(m))
            self.assertEqual(build_A(p), prev_table_by_definition(p), p)

    def test_table_properties(self):
        rng = random.Random(5)
        for _ in range(500):
            p = "".join(rng.choice("ABC") for _ in range(rng.randint(1, 25)))
            for i, a in enumerate(build_A(p), start=1):
                self.assertTrue(1 <= a <= i)
                if a == i:
                    self.assertNotIn(p[i - 1], p[:i - 1])      # new symbol
                else:
                    self.assertEqual(p[a - 1], p[i - 1])       # same symbol
                    self.assertNotIn(p[i - 1], p[a:i - 1])     # nothing closer


class TestCosts(unittest.TestCase):
    def test_all_distinct_is_quadratic(self):
        s = Stats()
        build_A("ABCDEFGH", s)
        self.assertEqual(s.comparisons, sum(range(8)))   # 0+1+...+7 = 28


if __name__ == "__main__":
    unittest.main()
