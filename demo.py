#!/usr/bin/env python3
"""Command-line demo of the CS311 pattern-matching project.

Run it from the project root (standard library only):

    python demo.py                      # interactive menu
    python demo.py --example 1          # ready-made example 1, 2 or 3
    python demo.py --all-examples       # run the three examples one after another
    python demo.py --text ABABAB --pattern ABA --mode exact
    python demo.py --text XYXYZZYX --pattern ABABCC --mode parameterized --window

Two kinds of matching
  exact          the pattern must appear symbol for symbol (KMP).
  parameterized  the pattern matches a text window if SOME one-to-one renaming
                 of its symbols turns it into that window.  Example: ABAB
                 p-matches XYXY and also QRQR, but not XXYY.
                 (This is the paper's parameterized matching, solved with KMP
                 whose equality test is replaced by Compare.)

Every run prints the input, the algorithm, all 0-based positions, the number of
matches, the tables, and a cross-check against the naive algorithm.
"""

import argparse
import sys

from patmatch import (Stats, build_A_fast, kmp_failure, kmp_param_failure,
                      kmp_param_search, kmp_search, naive_exact, naive_param)

RULE = "=" * 64
THIN = "-" * 64
MAX_SHOWN = 10          # list at most this many matched windows in detail

# Ready-to-run examples: (title, what to notice, text, pattern, mode, use_window)
EXAMPLES = {
    1: ("Exact matching with overlaps",
        "KMP finds overlapping occurrences: positions 0, 2 and 4 share symbols.",
        "ababababcabab", "abab", "exact", False),
    2: ("Parameterized matching with repeated symbols",
        "ABABCCBA p-matches XYXYZZYX (A->X, B->Y, C->Z) and QRQRSSRQ, "
        "but the repeated symbols must repeat in the same places.",
        "XYXYZZYXQRQRSSRQ", "ABABCCBA", "parameterized", False),
    3: ("Parameterized matching with the window optimization",
        "All symbols of the pattern are different, so every Compare must check that "
        "the new text symbol is new. The window answers that with one dictionary "
        "lookup instead of a scan (compare the two search-cost lines below; they count "
        "different operations, and the benchmark report has the real timings).",
        "abcdefghabcdefgaabcdefgh", "ABCDEFGH", "parameterized", True),
}


# ---------------------------------------------------------------------------
# Running one case and printing the result
# ---------------------------------------------------------------------------
def positions_marker(text, positions, width=80):
    """Two lines: the text, and ^ under every position where a match starts."""
    if len(text) > width:
        return None
    marks = [" "] * len(text)
    for p in positions:
        marks[p] = "^"
    return text + "\n" + "".join(marks).rstrip()


def mapping(pattern, window):
    """The symbol renaming pattern -> text window (as 'A->X, B->Y')."""
    pairs = {}
    for a, b in zip(pattern, window):
        pairs.setdefault(a, b)
    return ", ".join(f"{a}->{b}" for a, b in pairs.items())


def show_table(out, title, header, values):
    out.write(f"  {title}\n")
    width = max(len(str(x)) for x in list(header) + list(values))
    out.write("    index : " + " ".join(str(h).rjust(width) for h in header) + "\n")
    out.write("    value : " + " ".join(str(v).rjust(width) for v in values) + "\n")


def run_case(text, pattern, mode, use_window=False, out=None):
    """Run one matching case and print everything.  Returns the positions found.

    Raises ValueError for an empty pattern (the library's message is kept).
    """
    out = out or sys.stdout
    m = len(pattern)
    out.write(RULE + "\n")
    out.write(f"Text    : {text!r}  (length {len(text)})\n")
    out.write(f"Pattern : {pattern!r}  (length {m})\n")

    if mode == "exact":
        out.write("Mode    : exact matching\n")
        out.write("Algorithm: KMP (failure function + automaton), checked against naive search\n")
        fail = kmp_failure(pattern)                  # raises ValueError if empty
        found = kmp_search(pattern, text, fail)
        agree = found == naive_exact(pattern, text)
        out.write(THIN + "\n")
        show_table(out, "Failure table (fail[i] = longest proper border of pattern[1..i]):",
                   range(m + 1), fail)
    else:
        out.write("Mode    : parameterized matching (p-matching)\n")
        if use_window:
            out.write("Algorithm: parameterized KMP with the sliding-window optimization "
                      "(use_window=True)\n")
        else:
            out.write("Algorithm: parameterized KMP, default path (use_window=False)\n")
        table_a = build_A_fast(pattern)              # raises ValueError if empty
        fail = kmp_param_failure(pattern, table_a, use_window=use_window)
        stats = Stats()
        found = kmp_param_search(pattern, text, fail, table_a, stats, use_window=use_window)
        # cross-check: naive algorithm, and the other mode of the same algorithm
        other_stats = Stats()
        other_fail = kmp_param_failure(pattern, table_a, use_window=not use_window)
        other = kmp_param_search(pattern, text, other_fail, table_a, other_stats,
                                 use_window=not use_window)
        agree = found == naive_param(pattern, text) == other
        out.write(THIN + "\n")
        show_table(out, "Table A (A[i] = last earlier position with the same symbol, "
                        "or i if the symbol is new):", range(1, m + 1), table_a)
        show_table(out, "Failure table (fail[i] = longest proper prefix of pattern[1..i] "
                        "that p-matches its suffix):", range(m + 1), fail)
        # search-only cost (tables given), for this run and for the other window setting
        for label, st in (("selected", stats), ("other   ", other_stats)):
            win = use_window if label == "selected" else not use_window
            out.write(f"  Search cost, {label} ({'window' if win else 'no window'}): "
                      f"{st.comparisons:,} symbol comparisons, {st.window_ops:,} window operations\n")

    out.write(THIN + "\n")
    out.write(f"Matching positions (0-based): {found if found else 'none'}\n")
    out.write(f"Number of matches           : {len(found)}\n")
    marked = positions_marker(text, found)
    if marked and found:
        out.write("\n" + marked + "\n")
    if mode != "exact":
        for s in found[:MAX_SHOWN]:
            out.write(f"  at {s}: {text[s:s + m]!r}  via {mapping(pattern, text[s:s + m])}\n")
        if len(found) > MAX_SHOWN:
            out.write(f"  ... and {len(found) - MAX_SHOWN} more\n")
    check = "naive search" if mode == "exact" else "naive search and the other window setting"
    out.write(f"Cross-check against {check}: {'agree' if agree else 'DISAGREE (bug!)'}\n")
    out.write(RULE + "\n")
    return found


def run_example(number, out=None):
    out = out or sys.stdout
    title, note, text, pattern, mode, use_window = EXAMPLES[number]
    out.write(f"\nExample {number}: {title}\n{note}\n")
    return run_case(text, pattern, mode, use_window, out)


# ---------------------------------------------------------------------------
# Interactive part (input_fn is injectable so the tests can script a session)
# ---------------------------------------------------------------------------
class Quit(Exception):
    """The user typed q / quit, or the input ended."""


def ask(input_fn, out, prompt):
    out.write(prompt)
    out.flush()
    try:
        answer = input_fn("")
    except EOFError:
        out.write("\n(input ended)\n")
        raise Quit
    if answer.strip().lower() in ("q", "quit", "exit"):
        raise Quit
    return answer


def ask_nonempty(input_fn, out, prompt, what):
    while True:
        answer = ask(input_fn, out, prompt)
        if answer != "":
            return answer
        out.write(f"  The {what} must not be empty. Please try again (or q to quit).\n")


def ask_choice(input_fn, out, prompt, choices):
    """choices: {typed answer: value}.  Repeats until the answer is valid."""
    while True:
        answer = ask(input_fn, out, prompt).strip().lower()
        if answer in choices:
            return choices[answer]
        out.write(f"  Invalid choice {answer!r}. Please type one of: "
                  f"{', '.join(sorted(choices))} (or q to quit).\n")


def custom_case(input_fn, out):
    text = ask_nonempty(input_fn, out, "Text    : ", "text")
    pattern = ask_nonempty(input_fn, out, "Pattern : ", "pattern")
    mode = ask_choice(input_fn, out, "Mode (e = exact, p = parameterized): ",
                      {"e": "exact", "exact": "exact", "p": "parameterized",
                       "parameterized": "parameterized"})
    use_window = False
    if mode == "parameterized":
        use_window = ask_choice(input_fn, out, "Use the window optimization? (y/n): ",
                                {"y": True, "yes": True, "n": False, "no": False})
    run_case(text, pattern, mode, use_window, out)


MENU = """
CS311 pattern matching demo
  1  Example 1: exact matching
  2  Example 2: parameterized matching with repeated symbols
  3  Example 3: parameterized matching with the window optimization
  4  Enter your own text and pattern
  q  Quit"""


def interactive(input_fn=input, out=None):
    out = out or sys.stdout
    try:
        while True:
            out.write(MENU + "\n")
            choice = ask_choice(input_fn, out, "Your choice: ",
                                {"1": 1, "2": 2, "3": 3, "4": 4})
            if choice == 4:
                custom_case(input_fn, out)
            else:
                run_example(choice, out)
    except Quit:
        out.write("Goodbye.\n")
    return 0


# ---------------------------------------------------------------------------
def build_parser():
    p = argparse.ArgumentParser(
        description="Demo of exact and parameterized pattern matching (KMP).",
        epilog="With no arguments an interactive menu starts.")
    p.add_argument("--example", type=int, choices=sorted(EXAMPLES), help="run a ready-made example")
    p.add_argument("--all-examples", action="store_true", help="run all three examples")
    p.add_argument("--text", help="text to search in")
    p.add_argument("--pattern", help="pattern to search for")
    p.add_argument("--mode", choices=["exact", "parameterized"], default="exact",
                   help="matching mode (default: exact)")
    p.add_argument("--window", action="store_true",
                   help="parameterized mode only: use the sliding-window optimization")
    return p


def main(argv=None, input_fn=input, out=None):
    out = out or sys.stdout
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.all_examples:
        for number in sorted(EXAMPLES):
            run_example(number, out)
        return 0
    if args.example:
        run_example(args.example, out)
        return 0
    if args.text is not None or args.pattern is not None:
        if args.text is None or args.pattern is None:
            parser.error("--text and --pattern must be given together")
        if args.text == "" or args.pattern == "":
            out.write("Error: the text and the pattern must not be empty.\n")
            return 2
        if args.window and args.mode == "exact":
            out.write("Note: --window only applies to parameterized mode; ignored.\n")
        run_case(args.text, args.pattern, args.mode, args.window and args.mode != "exact", out)
        return 0
    return interactive(input_fn, out)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:             # e.g. `python demo.py --all-examples | head`
        sys.stderr.close()
        sys.exit(0)
