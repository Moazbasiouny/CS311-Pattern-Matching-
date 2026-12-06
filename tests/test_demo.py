"""Tests for demo.py: the printed output, the scripted interactive sessions, the
command-line options and error handling.  The core algorithms are tested
elsewhere; here the answers are checked against the independent oracles."""

import io
import os
import subprocess
import sys
import unittest

import demo
from patmatch.oracle import find_all_overlapping, find_all_p_matches
from tests.timeout_util import time_limit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_main(argv):
    out = io.StringIO()
    code = demo.main(argv, out=out)
    return code, out.getvalue()


def session(*answers):
    """Run the interactive menu with scripted answers (EOF after the last one)."""
    it = iter(answers)

    def fake_input(prompt=""):
        try:
            return next(it)
        except StopIteration:
            raise EOFError
    out = io.StringIO()
    code = demo.interactive(fake_input, out)
    return code, out.getvalue()


class TestExamples(unittest.TestCase):
    def test_there_are_three_examples_one_of_each_kind(self):
        self.assertEqual(sorted(demo.EXAMPLES), [1, 2, 3])
        kinds = [(e[4], e[5]) for _, e in sorted(demo.EXAMPLES.items())]
        self.assertEqual(kinds, [("exact", False), ("parameterized", False), ("parameterized", True)])

    def test_example_1_exact(self):
        code, text = run_main(["--example", "1"])
        self.assertEqual(code, 0)
        self.assertIn("Matching positions (0-based): [0, 2, 4, 9]", text)
        self.assertIn("Number of matches           : 4", text)
        self.assertIn("value : 0 0 0 1 2", text)                    # failure table of abab
        self.assertIn("Cross-check against naive search: agree", text)

    def test_example_2_parameterized_shows_the_papers_tables(self):
        code, text = run_main(["--example", "2"])
        self.assertEqual(code, 0)
        self.assertIn("value : 1 2 1 2 5 5 4 3", text)              # table A of ABABCCBA
        self.assertIn("value : 0 0 1 2 3 2 1 2 2", text)            # failure table
        self.assertIn("Matching positions (0-based): [0, 8]", text)
        self.assertIn("Number of matches           : 2", text)
        self.assertIn("default path (use_window=False)", text)
        self.assertIn("A->X, B->Y, C->Z", text)

    def test_example_3_uses_the_window_and_shows_both_costs(self):
        code, text = run_main(["--example", "3"])
        self.assertEqual(code, 0)
        self.assertIn("sliding-window optimization (use_window=True)", text)
        selected = [l for l in text.splitlines() if "Search cost, selected (window)" in l][0]
        other = [l for l in text.splitlines() if "Search cost, other    (no window)" in l][0]
        self.assertIn("0 symbol comparisons", selected)
        self.assertNotIn(" 0 window operations", selected)
        self.assertIn("0 window operations", other)
        self.assertIn("agree", text.splitlines()[-2])

    def test_every_example_matches_the_independent_oracle(self):
        for number, (_, _, text, pattern, mode, window) in demo.EXAMPLES.items():
            out = io.StringIO()
            found = demo.run_case(text, pattern, mode, window, out)
            expected = (find_all_overlapping(pattern, text) if mode == "exact"
                        else find_all_p_matches(pattern, text))
            self.assertEqual(found, expected, number)
            self.assertIn(f"Number of matches           : {len(expected)}", out.getvalue())

    def test_all_examples_flag_runs_all_three(self):
        code, text = run_main(["--all-examples"])
        self.assertEqual(code, 0)
        for n in (1, 2, 3):
            self.assertIn(f"Example {n}:", text)


class TestCostLinesComeFromRealStats(unittest.TestCase):
    """The two 'Search cost' lines must equal Stats objects computed independently
    in the same test (nothing hardcoded, nothing copied from an earlier run)."""

    @staticmethod
    def expected_lines(pattern, text, use_window):
        from patmatch import Stats, build_A_fast, kmp_param_failure, kmp_param_search
        A = build_A_fast(pattern)
        stats = {}
        for w in (False, True):
            st = Stats()
            fail = kmp_param_failure(pattern, A, use_window=w)
            kmp_param_search(pattern, text, fail, A, st, use_window=w)
            stats[w] = st

        def line(label, w):
            st = stats[w]
            return (f"  Search cost, {label} ({'window' if w else 'no window'}): "
                    f"{st.comparisons:,} symbol comparisons, {st.window_ops:,} window operations")
        return [line("selected", use_window), line("other   ", not use_window)]

    def shown_lines(self, text, pattern, use_window):
        out = io.StringIO()
        demo.run_case(text, pattern, "parameterized", use_window, out)
        return [l for l in out.getvalue().splitlines() if "Search cost" in l]

    def test_all_examples_and_both_settings(self):
        cases = [(t, p, w) for _, _, t, p, mode, ex_w in demo.EXAMPLES.values()
                 if mode == "parameterized" for w in (ex_w, not ex_w)]
        cases += [("XYXYZZYX", "ABABCC", False), ("aabbaabb", "xxyy", True), ("abc", "abcd", False)]
        for text, pattern, w in cases:
            self.assertEqual(self.shown_lines(text, pattern, w),
                             self.expected_lines(pattern, text, w), (text, pattern, w))

    def test_selected_and_other_lines_swap_with_the_setting(self):
        text, pattern = demo.EXAMPLES[2][2], demo.EXAMPLES[2][3]
        off, on = self.shown_lines(text, pattern, False), self.shown_lines(text, pattern, True)
        self.assertEqual(off[0].split(": ", 1)[1], on[1].split(": ", 1)[1])   # no-window cost
        self.assertEqual(off[1].split(": ", 1)[1], on[0].split(": ", 1)[1])   # window cost

    def test_example_output_is_deterministic(self):
        for n in demo.EXAMPLES:
            a, b = io.StringIO(), io.StringIO()
            demo.run_example(n, a)
            demo.run_example(n, b)
            self.assertEqual(a.getvalue(), b.getvalue())


class TestRunCase(unittest.TestCase):
    def test_no_match_is_reported_clearly(self):
        out = io.StringIO()
        self.assertEqual(demo.run_case("abc", "xyz", "exact", False, out), [])
        self.assertIn("Matching positions (0-based): none", out.getvalue())
        self.assertIn("Number of matches           : 0", out.getvalue())

    def test_both_window_settings_give_the_same_positions(self):
        for text, pattern in [("XYXYZZYX", "ABABCC"), ("aabbaabb", "xxyy"), ("abc", "abcd")]:
            a = demo.run_case(text, pattern, "parameterized", False, io.StringIO())
            b = demo.run_case(text, pattern, "parameterized", True, io.StringIO())
            self.assertEqual(a, b)
            self.assertEqual(a, find_all_p_matches(pattern, text))

    def test_empty_pattern_raises_the_library_error(self):
        for mode in ("exact", "parameterized"):
            with self.assertRaises(ValueError) as ctx:
                demo.run_case("abc", "", mode, False, io.StringIO())
            self.assertEqual(str(ctx.exception), "pattern must be non-empty")

    def test_long_matches_are_truncated_in_the_detail_list(self):
        out = io.StringIO()
        demo.run_case("ab" * 30, "ab", "parameterized", False, out)   # every 2-window has 2 distinct symbols
        self.assertIn("and 49 more", out.getvalue())          # 59 matches, 10 shown
        self.assertIn("Number of matches           : 59", out.getvalue())

    def test_other_symbols_and_spaces(self):
        found = demo.run_case("a b a b", "a b", "exact", False, io.StringIO())
        self.assertEqual(found, [0, 4])


class TestInteractive(unittest.TestCase):
    def test_menu_runs_an_example_then_quits(self):
        code, text = session("1", "q")
        self.assertEqual(code, 0)
        self.assertIn("Matching positions (0-based): [0, 2, 4, 9]", text)
        self.assertTrue(text.rstrip().endswith("Goodbye."))

    def test_custom_exact_session(self):
        code, text = session("4", "ababa", "aba", "e", "q")
        self.assertIn("Matching positions (0-based): [0, 2]", text)
        self.assertIn("Mode    : exact matching", text)

    def test_custom_parameterized_with_window(self):
        code, text = session("4", "XYXYX", "ABA", "p", "y", "q")
        self.assertIn("Matching positions (0-based): [0, 1, 2]", text)
        self.assertIn("use_window=True", text)

    def test_custom_parameterized_without_window(self):
        code, text = session("4", "XYXYX", "ABA", "parameterized", "no", "q")
        self.assertIn("use_window=False", text)

    def test_empty_text_and_pattern_are_asked_again(self):
        code, text = session("4", "", "abab", "", "ab", "e", "q")
        self.assertIn("The text must not be empty", text)
        self.assertIn("The pattern must not be empty", text)
        self.assertIn("Matching positions (0-based): [0, 2]", text)

    def test_invalid_choices_are_asked_again(self):
        code, text = session("9", "", "hello", "4", "abab", "ab", "x", "maybe-exact", "e", "q")
        self.assertEqual(text.count("Invalid choice"), 5)    # menu: 9, '', hello; mode: x, maybe-exact
        self.assertIn("Matching positions (0-based): [0, 2]", text)

    def test_invalid_window_answer_is_asked_again(self):
        code, text = session("4", "abab", "ab", "p", "perhaps", "n", "q")
        self.assertIn("Invalid choice 'perhaps'", text)
        self.assertIn("use_window=False", text)

    def test_quit_at_any_prompt(self):
        for answers in (("q",), ("4", "q"), ("4", "abc", "q"), ("4", "abc", "a", "q"),
                        ("4", "abc", "a", "p", "q")):
            code, text = session(*answers)
            self.assertEqual(code, 0, answers)
            self.assertIn("Goodbye.", text)

    def test_end_of_input_exits_cleanly(self):
        for answers in ((), ("4",), ("4", "abc"), ("4", "abc", "a", "p")):
            code, text = session(*answers)
            self.assertEqual(code, 0, answers)
            self.assertIn("(input ended)", text)
            self.assertIn("Goodbye.", text)

    def test_several_runs_in_one_session(self):
        code, text = session("1", "2", "3", "q")
        self.assertEqual(text.count("Number of matches"), 3)


class TestCommandLine(unittest.TestCase):
    def test_text_pattern_exact(self):
        code, text = run_main(["--text", "ababab", "--pattern", "abab"])
        self.assertEqual(code, 0)
        self.assertIn("[0, 2]", text)

    def test_text_pattern_parameterized_with_window(self):
        code, text = run_main(["--text", "XYXY", "--pattern", "AB", "--mode", "parameterized", "--window"])
        self.assertEqual(code, 0)
        self.assertIn("use_window=True", text)
        self.assertIn("Number of matches           : 3", text)

    def test_window_flag_is_ignored_for_exact_with_a_note(self):
        code, text = run_main(["--text", "abab", "--pattern", "ab", "--window"])
        self.assertEqual(code, 0)
        self.assertIn("--window only applies to parameterized mode", text)

    def test_empty_text_or_pattern_is_a_clean_error(self):
        for argv in (["--text", "abc", "--pattern", ""], ["--text", "", "--pattern", "a"]):
            code, text = run_main(argv)
            self.assertEqual(code, 2)
            self.assertIn("must not be empty", text)

    def test_text_without_pattern_is_rejected(self):
        with self.assertRaises(SystemExit) as ctx:
            demo.main(["--text", "abc"], out=io.StringIO())
        self.assertEqual(ctx.exception.code, 2)

    def test_invalid_option_values_are_rejected(self):
        for argv in (["--mode", "fuzzy", "--text", "a", "--pattern", "a"], ["--example", "7"]):
            with self.assertRaises(SystemExit) as ctx:
                demo.main(argv, out=io.StringIO())
            self.assertEqual(ctx.exception.code, 2)


class TestRealProcess(unittest.TestCase):
    """The demo launched exactly as a user would, from the project root."""

    def launch(self, args, stdin=""):
        return subprocess.run([sys.executable, "demo.py", *args], cwd=ROOT, input=stdin,
                              capture_output=True, text=True, timeout=30)

    def test_example_from_the_command_line(self):
        r = self.launch(["--example", "2"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Matching positions (0-based): [0, 8]", r.stdout)
        self.assertEqual(r.stderr, "")

    def test_interactive_through_stdin(self):
        r = self.launch([], stdin="4\nXYXYX\nABA\np\ny\nq\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Matching positions (0-based): [0, 1, 2]", r.stdout)

    def test_interactive_with_closed_stdin(self):
        r = self.launch([], stdin="")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Goodbye.", r.stdout)
        self.assertNotIn("Traceback", r.stderr)


def _guard_every_test(default_seconds=60):
    for obj in list(globals().values()):
        if isinstance(obj, type) and issubclass(obj, unittest.TestCase) \
                and obj.__module__ == __name__:
            for name, fn in list(vars(obj).items()):
                if name.startswith("test_") and not getattr(fn, "_guarded", False):
                    setattr(obj, name, time_limit(default_seconds)(fn))


_guard_every_test()


if __name__ == "__main__":
    unittest.main()
