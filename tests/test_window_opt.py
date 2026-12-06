"""Phase B tests: SlidingWindow and the sliding-window Compare / KMP loops.

Structure
    1. the timeout guard itself
    2. SlidingWindow unit tests (invariant checked after every operation)
    3. compare(..., window=...) against Phase A compare and the oracles
    4. window invariants inside the real KMP loops (checked at every step)
    5. Phase A vs Phase B on exhaustive and seeded random inputs
    6. long periodic and random texts
    7. cost bounds (no rescanning), signatures, edge cases, limitations

Every test that could hang carries @time_limit.
"""

import inspect
import itertools
import random
import unittest
from unittest import mock

import patmatch.parameterized as param_module
import tests.test_param_search as phase3          # module import: reuse make_case
from patmatch.oracle import (find_all_p_matches, p_match_bijection,
                             param_failure_by_definition)
from patmatch.parameterized import (compare, kmp_param_failure,
                                    kmp_param_failure_straightforward,
                                    kmp_param_search,
                                    kmp_param_search_straightforward,
                                    naive_param)
from patmatch.prev_table import build_A
from patmatch.stats import Stats
from patmatch.window import SlidingWindow
from tests.timeout_util import time_limit

EMPTY = "pattern must be non-empty"


def strings(alphabet, min_len, max_len):
    for n in range(min_len, max_len + 1):
        for t in itertools.product(alphabet, repeat=n):
            yield "".join(t)


def window_at(text, start, end, stats=None):
    """A SlidingWindow holding text[start:end], built with the public operations."""
    w = SlidingWindow(text, position=0, stats=stats)
    for _ in range(end):
        w.push_right()
    w.shrink_to(end - start)
    return w


class CheckedWindow(SlidingWindow):
    """SlidingWindow that re-verifies its invariant after EVERY add and remove."""
    operations = 0

    def push_right(self):
        super().push_right()
        self.check_invariant()
        CheckedWindow.operations += 1

    def pop_left(self):
        super().pop_left()
        self.check_invariant()
        CheckedWindow.operations += 1


# ---------------------------------------------------------------------------
class TestTimeoutGuard(unittest.TestCase):
    """The timeout guard must really stop an infinite loop, on every platform.

    The infinite loops run in a CHILD PROCESS with a hard outer limit, so a broken
    guard makes the test FAIL (the child is killed) instead of hanging the suite;
    this works the same on Linux and Windows.
    """

    CHILD = (
        "import sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from tests.timeout_util import {guard}\n"
        "@{guard}(0.5)\n"
        "def hangs():\n"
        "    while True:\n"
        "        pass\n"
        "try:\n"
        "    hangs()\n"
        "except AssertionError as e:\n"
        "    print('STOPPED:', e)\n"
        "    sys.exit(0)\n"
        "sys.exit(3)\n")
    OUTER_LIMIT = 30          # seconds; the guard itself fires after 0.5 s

    def run_child(self, guard):
        import os
        import subprocess
        import sys
        import time
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        started = time.time()
        try:
            r = subprocess.run([sys.executable, "-c", self.CHILD.format(guard=guard), root],
                               capture_output=True, text=True, timeout=self.OUTER_LIMIT)
        except subprocess.TimeoutExpired:
            self.fail(f"{guard} did not stop an infinite loop within {self.OUTER_LIMIT} s "
                      "(the child process was killed)")
        return r, time.time() - started

    def check_stopped(self, guard):
        r, elapsed = self.run_child(guard)
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
        self.assertIn("STOPPED:", r.stdout)
        self.assertIn("hangs exceeded 0.5 s (possible infinite loop)", r.stdout)
        self.assertLess(elapsed, self.OUTER_LIMIT)

    def test_guard_stops_an_infinite_loop(self):
        # time_limit: SIGALRM on Unix, the watcher-thread guard on Windows
        self.check_stopped("time_limit")

    def test_portable_guard_stops_an_infinite_loop(self):
        # the Windows-capable guard, exercised on every platform
        self.check_stopped("time_limit_thread")

    def test_without_a_guard_the_outer_limit_kills_the_child(self):
        # proves the outer bound itself works: an unguarded loop is killed, not waited for
        import subprocess
        import sys
        with self.assertRaises(subprocess.TimeoutExpired):
            subprocess.run([sys.executable, "-c", "while True: pass"], timeout=2,
                           capture_output=True)

    def test_guard_lets_normal_code_through(self):
        @time_limit(5)
        def fine():
            return 42
        self.assertEqual(fine(), 42)

    def test_portable_guard_lets_normal_code_through_and_leaves_no_stray_exception(self):
        from tests.timeout_util import time_limit_thread

        @time_limit_thread(0.2)
        def fine():
            return 42
        self.assertEqual(fine(), 42)
        import time
        time.sleep(0.5)                  # well past the guard's limit: nothing may fire now
        self.assertEqual(sum(range(1000)), 499500)


# ---------------------------------------------------------------------------
class TestSlidingWindowUnit(unittest.TestCase):
    def test_basic_push_pop_contains(self):
        w = SlidingWindow("ABCA")
        self.assertEqual(len(w), 0)
        self.assertFalse(w.contains("A"))
        w.push_right(); w.check_invariant()           # A
        w.push_right(); w.check_invariant()           # AB
        self.assertTrue(w.contains("A") and w.contains("B"))
        self.assertFalse(w.contains("C"))
        w.pop_left(); w.check_invariant()             # B
        self.assertFalse(w.contains("A"))
        self.assertEqual((w.start, w.end), (1, 2))

    def test_duplicates_are_counted(self):
        w = SlidingWindow("AAB")
        w.push_right(); w.push_right()                # AA
        self.assertEqual(w.counts, {"A": 2})
        w.pop_left()                                  # A (still there)
        self.assertTrue(w.contains("A"))
        self.assertEqual(w.counts, {"A": 1})
        w.pop_left()                                  # empty: key must be gone
        self.assertEqual(w.counts, {})
        self.assertFalse(w.contains("A"))

    def test_shrink_to(self):
        w = SlidingWindow("ABCDE")
        for _ in range(5):
            w.push_right()
        w.shrink_to(5)                                # no-op
        self.assertEqual(len(w), 5)
        w.shrink_to(2)                                # keeps the NEWEST two: D, E
        self.assertEqual((w.start, w.end), (3, 5))
        self.assertEqual(w.counts, {"D": 1, "E": 1})
        w.shrink_to(0)
        self.assertEqual(w.counts, {})
        self.assertEqual((w.start, w.end), (5, 5))
        w.check_invariant()

    def test_start_position(self):
        w = SlidingWindow("ABCD", position=2)
        self.assertEqual((w.start, w.end, len(w)), (2, 2, 0))
        w.push_right()                                # adds text[2] = C
        self.assertEqual(w.counts, {"C": 1})
        with self.assertRaises(ValueError):
            SlidingWindow("AB", position=3)
        with self.assertRaises(ValueError):
            SlidingWindow("AB", position=-1)

    def test_errors(self):
        w = SlidingWindow("AB")
        with self.assertRaises(IndexError):
            w.pop_left()                              # empty
        w.push_right(); w.push_right()
        with self.assertRaises(IndexError):
            w.push_right()                            # past the end
        with self.assertRaises(ValueError):
            w.shrink_to(3)                            # cannot grow
        with self.assertRaises(ValueError):
            w.shrink_to(-1)
        w.check_invariant()                           # failed calls changed nothing

    def test_invariant_checker_detects_corruption(self):
        w = SlidingWindow("ABC")
        w.push_right(); w.push_right()
        w.counts["A"] = 2                             # wrong count
        with self.assertRaises(AssertionError):
            w.check_invariant()
        w.counts["A"] = 1
        w.counts["Z"] = 0                             # stale zero-count key
        with self.assertRaises(AssertionError):
            w.check_invariant()
        del w.counts["Z"]
        w.check_invariant()
        w.start = 5                                   # impossible bounds
        with self.assertRaises(AssertionError):
            w.check_invariant()

    @time_limit(60)
    def test_invariant_after_every_operation_random_walks(self):
        rng = random.Random(2026)
        steps = 0
        for _ in range(400):
            n = rng.randint(1, 40)
            text = [rng.randrange(rng.randint(1, 6)) for _ in range(n)]
            w = SlidingWindow(text, position=rng.randint(0, n))
            for _ in range(80):
                op = rng.choice(("push", "pop", "shrink", "query"))
                if op == "push" and w.end < n:
                    w.push_right()
                elif op == "pop" and len(w) > 0:
                    w.pop_left()
                elif op == "shrink":
                    w.shrink_to(rng.randint(0, len(w)))
                elif op == "query":
                    sym = rng.randrange(7)
                    self.assertEqual(w.contains(sym), sym in text[w.start:w.end])
                w.check_invariant()                   # after EVERY operation
                steps += 1
        self.assertGreater(steps, 30000)

    def test_ops_are_counted(self):
        stats = Stats()
        w = SlidingWindow("ABAB", stats=stats)
        w.push_right(); w.push_right(); w.contains("A"); w.pop_left()
        self.assertEqual(w.ops, 4)
        self.assertEqual(stats.window_ops, 4)
        self.assertEqual(stats.comparisons, 0)        # lookups are not comparisons

    def test_unhashable_symbols_are_a_documented_limitation(self):
        w = SlidingWindow([[1], [2]])
        with self.assertRaises(TypeError):
            w.push_right()


# ---------------------------------------------------------------------------
class TestCompareWithWindow(unittest.TestCase):
    @time_limit(120)
    def test_window_compare_equals_phase_a_and_oracle_exhaustively(self):
        total = new_case = 0
        plans = ((range(1, 6), range(1, 8), "AB", "XY"),
                 (range(1, 5), range(1, 6), "ABC", "XYZ"))
        for ms, ns, palpha, talpha in plans:
            for m in ms:
                for n in ns:
                    for p in strings(palpha, m, m):
                        A = build_A(p)
                        for t in strings(talpha, n, n):
                            for i in range(m):
                                for j in range(i, n):
                                    if not p_match_bijection(p[:i], t[j - i:j]):
                                        continue          # precondition fails
                                    w = window_at(t, j - i, j)
                                    got = compare(A, t, i, j, window=w)
                                    self.assertEqual(got, compare(A, t, i, j), (p, t, i, j))
                                    self.assertEqual(
                                        got, p_match_bijection(p[:i + 1], t[j - i:j + 1]),
                                        (p, t, i, j))
                                    total += 1
                                    new_case += (A[i] == i + 1)
        self.assertGreater(total, 100000)
        self.assertGreater(new_case, 30000)           # the optimized branch is exercised
        print(f"\n[window compare exhaustive] {total} calls ({new_case} in the A[i]=i case)")

    def test_lookup_replaces_scan(self):
        # all-distinct pattern, window of 4 symbols: Phase A scans 4, Phase B looks up once
        A = build_A("ABCDE")
        text = "VWXYZ"
        a, b = Stats(), Stats()
        w = window_at(text, 0, 4, b)
        b.window_ops = 0
        self.assertTrue(compare(A, text, 4, 4, a))
        self.assertTrue(compare(A, text, 4, 4, b, w))
        self.assertEqual(a.comparisons, 4)
        self.assertEqual((b.comparisons, b.window_ops), (0, 1))

    def test_repeat_case_ignores_window_content_but_not_position(self):
        A = build_A("AAAA")
        text = "QQQR"
        w = window_at(text, 0, 3)
        self.assertFalse(compare(A, text, 3, 3, window=w))   # repeat case, R != Q
        self.assertTrue(compare(A, "QQQQ", 3, 3, window=window_at("QQQQ", 0, 3)))

    def test_misplaced_window_is_rejected(self):
        A = build_A("ABC")
        text = "XYZ"
        for start, end in ((0, 1), (1, 2), (0, 0), (1, 1)):
            w = window_at(text, start, end)
            with self.assertRaises(ValueError):
                compare(A, text, 2, 2, window=w)               # needs text[0:2]
        # a window over a DIFFERENT text object (even an equal one) is rejected
        with self.assertRaises(ValueError):
            compare(A, text, 2, 2, window=window_at("XYZ"[:], 0, 2) if False
                    else window_at(list(text), 0, 2))

    def test_window_does_not_change_phase_a_default(self):
        A = build_A("ABAB")
        self.assertTrue(compare(A, "XYXY", 3, 3))              # no window: as before


# ---------------------------------------------------------------------------
class TestInvariantsInsideKMP(unittest.TestCase):
    """Run the real loops with a window that re-verifies itself after every
    add/remove, and a Compare spy that checks the window against the text."""

    def run_checked(self, pattern, text, which):
        CheckedWindow.operations = 0
        spy_calls = []
        real = param_module.compare

        def spy(A, txt, i, j, stats=None, window=None):
            self.assertIsNotNone(window)
            # the window is EXACTLY the previous i text symbols text[j-i:j]
            self.assertEqual((window.start, window.end), (j - i, j))
            self.assertEqual(len(window), i)
            window.check_invariant()
            spy_calls.append((i, j))
            return real(A, txt, i, j, stats, window)

        with mock.patch.object(param_module, "SlidingWindow", CheckedWindow), \
                mock.patch.object(param_module, "compare", spy):
            if which == "failure":
                result = kmp_param_failure(pattern, use_window=True)
            else:
                result = kmp_param_search(pattern, text, use_window=True)
        return result, len(spy_calls)

    @time_limit(120)
    def test_failure_window_invariants(self):
        calls = ops = 0
        for p in strings("ABC", 1, 7):
            result, c = self.run_checked(p, None, "failure")
            self.assertEqual(result, kmp_param_failure_straightforward(p))
            calls += c
            ops += CheckedWindow.operations
        self.assertGreater(calls, 5000)
        self.assertGreater(ops, 5000)

    @time_limit(180)
    def test_search_window_invariants_exhaustive_small(self):
        calls = ops = 0
        for p in strings("AB", 1, 4):
            for t in strings("XYZ", 0, 6):
                result, c = self.run_checked(p, t, "search")
                self.assertEqual(result, naive_param(p, t), (p, t))
                calls += c
                ops += CheckedWindow.operations
        self.assertGreater(calls, 10000)
        self.assertGreater(ops, 10000)

    @time_limit(120)
    def test_search_window_invariants_random(self):
        rng = random.Random(77)
        for _ in range(600):
            pattern, text = phase3.TestRandomSeeded.make_case(rng)
            result, _ = self.run_checked(pattern, text, "search")
            self.assertEqual(result, find_all_p_matches(pattern, text))

    def test_window_follows_state_through_a_match_and_a_failure(self):
        # P = ABA, T = XYXYXZ (the worked example): windows seen by Compare(k, j)
        seen = []
        real = param_module.compare

        def spy(A, txt, i, j, stats=None, window=None):
            seen.append((j, i, tuple(txt[window.start:window.end])))
            return real(A, txt, i, j, stats, window)
        with mock.patch.object(param_module, "compare", spy):
            self.assertEqual(kmp_param_search("ABA", "XYXYXZ", fail=[0, 0, 1, 2], use_window=True), [0, 1, 2])
        self.assertEqual(seen, [
            (0, 0, ()),              # k=0
            (1, 1, ("X",)),
            (2, 2, ("X", "Y")),
            (3, 2, ("Y", "X")),      # after match at 0: k=fail[3]=2, window = text[1:3]
            (4, 2, ("X", "Y")),      # text[2:4]
            (5, 2, ("Y", "X")),      # text[3:5]; Z fails ...
            (5, 1, ("X",)),          # ... fall back to k=fail[2]=1: window shrinks to newest 1
        ])


# ---------------------------------------------------------------------------
class TestPhaseAvsPhaseB(unittest.TestCase):
    @time_limit(180)
    def test_failure_tables_exhaustive(self):
        n = 0
        for alphabet, max_len in (("AB", 12), ("ABC", 8), ("ABCD", 6)):
            for p in strings(alphabet, 1, max_len):
                fast = kmp_param_failure(p, use_window=True)
                self.assertEqual(fast, kmp_param_failure_straightforward(p), p)
                self.assertEqual(fast, param_failure_by_definition(p), p)
                n += 1
        self.assertEqual(n, 23490)

    @time_limit(300)
    def test_search_exhaustive(self):
        total = 0
        plans = (("AB", (1, 6), "AB", (0, 10)),
                 ("AB", (1, 5), "XYZ", (0, 7)),
                 ("ABC", (1, 4), "WXYZ", (0, 5)),
                 ("ABC", (1, 5), "XY", (0, 8)),
                 ("ABCD", (1, 4), "ABCD", (0, 5)))
        for palpha, (pl, ph), talpha, (tl, th) in plans:
            texts = list(strings(talpha, tl, th))
            for p in strings(palpha, pl, ph):
                A = build_A(p)
                fail_a = kmp_param_failure_straightforward(p, A)
                fail_b = kmp_param_failure(p, A, use_window=True)
                self.assertEqual(fail_a, fail_b, p)
                for t in texts:
                    a = kmp_param_search_straightforward(p, t, fail_a, A)
                    b = kmp_param_search(p, t, fail_b, A, use_window=True)
                    self.assertEqual(b, a, (p, t))
                    self.assertEqual(b, naive_param(p, t), (p, t))
                    total += 1
        self.assertGreater(total, 1000000)
        print(f"\n[phase A vs B exhaustive] {total} (pattern, text) pairs")

    @time_limit(120)
    def test_search_against_independent_oracle(self):
        for p in strings("AB", 1, 5):
            for t in strings("XYZ", 0, 6):
                self.assertEqual(kmp_param_search(p, t, use_window=True), find_all_p_matches(p, t), (p, t))

    @time_limit(180)
    def test_seeded_random_with_planted_and_overlapping_occurrences(self):
        rng = random.Random(311_2026)               # same seed as the Phase 3 test
        overlapping = nonempty = 0
        for _ in range(6000):
            pattern, text = phase3.TestRandomSeeded.make_case(rng)
            a = kmp_param_search_straightforward(pattern, text)
            b = kmp_param_search(pattern, text, use_window=True)
            self.assertEqual(b, a, (pattern, text))
            self.assertEqual(b, find_all_p_matches(pattern, text), (pattern, text))
            self.assertEqual(kmp_param_failure(pattern, use_window=True),
                             kmp_param_failure_straightforward(pattern))
            m = len(pattern)
            for s in b:
                self.assertTrue(p_match_bijection(pattern, text[s:s + m]))
            nonempty += bool(b)
            overlapping += any(y - x < m for x, y in zip(b, b[1:]))
        self.assertGreater(nonempty, 1500)
        self.assertGreater(overlapping, 100)
        print(f"\n[phase A vs B random] 6000 cases, {nonempty} with occurrences, "
              f"{overlapping} with overlapping occurrences")

    def test_pattern_shapes_and_overlaps(self):
        cases = (("ABABCCBA", "XYXYZZYX", [0]),
                 ("ABA", "XYXYX", [0, 1, 2]),                # overlapping
                 ("ABAB", "XYXYXY", [0, 1, 2]),              # alternating
                 ("AAA", "QQQQQQ", [0, 1, 2, 3]),            # all equal
                 ("AAA", "QQRQQQ", [3]),
                 ("ABCD", "WXYZWXYZ", [0, 1, 2, 3, 4]),      # all distinct
                 ("ABC", "XXYZZ", [1]),
                 ("ABAC", "XYXZXYXZ", [0, 2, 4]),
                 ("AAB", "XXYYYXXZ", [0, 3, 5]),
                 ("ABAB", "XYXXYX", []))
        for p, t, expected in cases:
            self.assertEqual(kmp_param_search(p, t, use_window=True), expected, (p, t))
            self.assertEqual(kmp_param_search_straightforward(p, t), expected, (p, t))
        self.assertEqual(kmp_param_failure("AAAA", use_window=True), [0, 0, 1, 2, 3])
        self.assertEqual(kmp_param_failure("ABCD", use_window=True), [0, 0, 1, 2, 3])
        self.assertEqual(kmp_param_failure("ABAB", use_window=True), [0, 0, 1, 2, 3])
        self.assertEqual(kmp_param_failure("ABABCCBA", use_window=True), [0, 0, 1, 2, 3, 2, 1, 2, 2])

    def test_use_window_false_is_the_reference(self):
        rng = random.Random(5)
        for _ in range(200):
            p, t = phase3.TestRandomSeeded.make_case(rng)
            self.assertEqual(kmp_param_search(p, t, use_window=False),
                             kmp_param_search_straightforward(p, t))
            self.assertEqual(kmp_param_failure(p, use_window=False),
                             kmp_param_failure_straightforward(p))

    def test_use_window_false_never_touches_a_window(self):
        stats = Stats()
        kmp_param_search("ABCDE", "VWXYZVWXYZ", stats=stats, use_window=False)
        self.assertEqual(stats.window_ops, 0)
        self.assertGreater(stats.comparisons, 0)

    def test_use_window_flag_is_honoured_by_the_failure_function(self):
        # results are identical either way, so only the cost counters can tell
        pattern = "ABCDEFGH"                       # all distinct: every Compare scans in Phase A
        off, on = Stats(), Stats()
        self.assertEqual(kmp_param_failure(pattern, stats=off, use_window=False),
                         kmp_param_failure(pattern, stats=on, use_window=True))
        self.assertEqual(off.window_ops, 0)
        self.assertGreater(off.comparisons, 0)     # Phase A scanned
        self.assertGreater(on.window_ops, 0)
        self.assertEqual(on.comparisons, 0)        # Phase B only looked up


# ---------------------------------------------------------------------------
class TestLongTexts(unittest.TestCase):
    @time_limit(120)
    def test_long_periodic_texts(self):
        rng = random.Random(1)
        for _ in range(40):
            unit = [rng.randrange(1, 6) for _ in range(rng.randint(1, 7))]
            text = unit * rng.randint(500, 3000)
            m = rng.randint(1, 12)
            pattern = [rng.randrange(rng.randint(1, 5)) for _ in range(m)]
            self.assertEqual(kmp_param_search(pattern, text, use_window=True), naive_param(pattern, text))

    @time_limit(120)
    def test_pattern_cut_from_a_periodic_text_overlaps_heavily(self):
        # every window of an all-distinct periodic text matches an all-distinct pattern
        period = 7
        text = list(range(period)) * 900
        pattern = [100 + i for i in range(period)]
        got = kmp_param_search(pattern, text, use_window=True)
        self.assertEqual(got, list(range(len(text) - period + 1)))
        self.assertEqual(got, naive_param(pattern, text))

    @time_limit(120)
    def test_long_random_texts(self):
        rng = random.Random(2)
        for _ in range(30):
            sigma = rng.randint(1, 5)
            text = [rng.randrange(sigma) for _ in range(rng.randint(5000, 20000))]
            m = rng.randint(1, 25)
            pattern = [rng.randrange(rng.randint(1, 4)) for _ in range(m)]
            fast = kmp_param_search(pattern, text, use_window=True)
            self.assertEqual(fast, naive_param(pattern, text))
            for s in fast[:50]:
                self.assertTrue(p_match_bijection(pattern, text[s:s + m]))

    @time_limit(120)
    def test_long_text_against_phase_a(self):
        rng = random.Random(3)
        for _ in range(10):
            text = [rng.randrange(3) for _ in range(8000)]
            pattern = [rng.randrange(3) for _ in range(rng.randint(2, 10))]
            self.assertEqual(kmp_param_search(pattern, text, use_window=True),
                             kmp_param_search_straightforward(pattern, text))


# ---------------------------------------------------------------------------
class TestCostBounds(unittest.TestCase):
    def test_window_work_is_linear_in_the_text(self):
        # n pushes + <= n pops + <= 2n lookups  =>  <= 4n dictionary operations
        rng = random.Random(9)
        for _ in range(300):
            m = rng.randint(1, 10)
            n = rng.randint(0, 200)
            p = "".join(rng.choice("ABCDE") for _ in range(m))
            t = "".join(rng.choice("VWXYZ"[:rng.randint(1, 5)]) for _ in range(n))
            A = build_A(p)
            fail = kmp_param_failure(p, A, use_window=True)
            s = Stats()
            kmp_param_search(p, t, fail, A, s, use_window=True)
            self.assertLessEqual(s.window_ops, 4 * n, (p, t))
            f = Stats()
            kmp_param_failure(p, A, f, use_window=True)
            self.assertLessEqual(f.window_ops, 4 * m, p)

    def test_no_rescanning_all_distinct_worst_case_for_phase_a(self):
        # all-distinct pattern vs periodic text: every Compare is the A[i]=i case
        m, n = 100, 5000
        pattern = list(range(m))
        text = [1000 + (i % m) for i in range(n)]
        A = build_A(pattern)
        fail = kmp_param_failure(pattern, A, use_window=True)
        a, b = Stats(), Stats()
        ra = kmp_param_search_straightforward(pattern, text, fail, A, a)
        rb = kmp_param_search(pattern, text, fail, A, b, use_window=True)
        self.assertEqual(ra, rb)
        self.assertGreater(a.comparisons, 100000)        # quadratic-ish: ~ n*m/2
        self.assertEqual(b.comparisons, 0)               # no scans at all
        self.assertLessEqual(b.window_ops, 4 * n)

    def test_repeat_heavy_input_unchanged(self):
        n, m = 2000, 50
        a, b = Stats(), Stats()
        kmp_param_search_straightforward("A" * m, "Q" * n, stats=a)
        kmp_param_search("A" * m, "Q" * n, stats=b, use_window=True)
        self.assertLessEqual(b.comparisons, 2 * (n + m))
        self.assertLessEqual(b.comparisons, a.comparisons)

    def test_window_ops_grow_linearly_when_text_doubles(self):
        pattern = list(range(30))
        ops = []
        for n in (4000, 8000, 16000):
            text = [500 + (i % 30) for i in range(n)]
            A = build_A(pattern)
            fail = kmp_param_failure(pattern, A, use_window=True)
            s = Stats()
            kmp_param_search(pattern, text, fail, A, s, use_window=True)
            ops.append(s.window_ops)
        self.assertLessEqual(ops[1], 2.1 * ops[0])
        self.assertLessEqual(ops[2], 2.1 * ops[1])

    def test_stats_do_not_change_results(self):
        for p, t in (("ABAB", "XYXYXY"), ("AAB", "XXYYYXXZ")):
            self.assertEqual(kmp_param_search(p, t, stats=Stats(), use_window=True), kmp_param_search(p, t, use_window=True))
            self.assertEqual(kmp_param_failure(p, stats=Stats(), use_window=True), kmp_param_failure(p, use_window=True))


# ---------------------------------------------------------------------------
class TestSignaturesAndEdges(unittest.TestCase):
    def test_public_signatures_extended_only_at_the_end(self):
        def names(f):
            return list(inspect.signature(f).parameters)
        self.assertEqual(names(compare), ["A", "text", "i", "j", "stats", "window"])
        self.assertEqual(names(kmp_param_failure), ["pattern", "A", "stats", "use_window"])
        self.assertEqual(names(kmp_param_search),
                         ["pattern", "text", "fail", "A", "stats", "use_window"])
        self.assertEqual(inspect.signature(kmp_param_search).parameters["use_window"].kind,
                         inspect.Parameter.KEYWORD_ONLY)
        # old positional call style still works
        self.assertEqual(kmp_param_search("ABA", "XYXYX", None, None, Stats(), use_window=True), [0, 1, 2])

    def test_empty_pattern(self):
        for f in (lambda: kmp_param_failure("", use_window=True), lambda: kmp_param_search("", "ABC", use_window=True),
                  lambda: kmp_param_search("", "", use_window=False),
                  lambda: kmp_param_failure_straightforward(""),
                  lambda: kmp_param_search_straightforward("", "A")):
            with self.assertRaises(ValueError) as ctx:
                f()
            self.assertEqual(str(ctx.exception), EMPTY)

    def test_empty_text_and_pattern_longer_than_text(self):
        for p, t in (("A", ""), ("AB", ""), ("AB", "X"), ("ABC", "XY"), ("AAAA", "QQQ")):
            self.assertEqual(kmp_param_search(p, t, use_window=True), [])
            self.assertEqual(kmp_param_search_straightforward(p, t), [])

    def test_single_symbol_pattern(self):
        for text in ("X", "XYZ", "XXXX", "ABABAB"):
            self.assertEqual(kmp_param_search("A", text, use_window=True), list(range(len(text))))
        self.assertEqual(kmp_param_failure("A", use_window=True), [0, 0])

    def test_non_string_hashable_symbols(self):
        self.assertEqual(kmp_param_search([1, 2, 1], [7, 8, 7, 8, 7], use_window=True), [0, 1, 2])
        self.assertEqual(kmp_param_search((1, 1), (5, 5, 5), use_window=True), [0, 1])
        self.assertEqual(kmp_param_search([(0, 1), (2, 3)], [(9, 9), (8, 8), (9, 9)], use_window=True), [0, 1])

    def test_unhashable_symbols_work_in_phase_a_only(self):
        # documented limitation: Phase B needs hashable symbols, Phase A only ==
        pattern, text = [[1], [2], [1]], [[5], [6], [5]]
        self.assertEqual(kmp_param_search_straightforward(pattern, text), [0])
        self.assertEqual(kmp_param_search(pattern, text, use_window=False), [0])
        with self.assertRaises(TypeError):
            kmp_param_search(pattern, text, use_window=True)

    def test_inputs_not_modified(self):
        p, t = list("ABAB"), list("XYXYXY")
        p0, t0 = p[:], t[:]
        kmp_param_failure(p, use_window=True)
        kmp_param_search(p, t, use_window=True)
        self.assertEqual((p, t), (p0, t0))

    def test_precomputed_tables_are_validated(self):
        with self.assertRaises(ValueError):
            kmp_param_search("ABAB", "XYXY", fail=[0, 0, 1], use_window=True)
        with self.assertRaises(ValueError):
            kmp_param_search("ABAB", "XYXY", A=[1, 2], use_window=True)
        with self.assertRaises(ValueError):
            kmp_param_failure("ABAB", A=[1], use_window=True)


def _guard_every_test(default_seconds=60):
    """Give every test in this module a timeout, so no bug can hang the run.

    Tests that already carry their own @time_limit keep it.
    """
    for obj in list(globals().values()):
        if isinstance(obj, type) and issubclass(obj, unittest.TestCase) \
                and obj.__module__ == __name__:
            for name, fn in list(vars(obj).items()):
                if name.startswith("test_") and not getattr(fn, "_guarded", False):
                    setattr(obj, name, time_limit(default_seconds)(fn))


_guard_every_test()


if __name__ == "__main__":
    unittest.main()
