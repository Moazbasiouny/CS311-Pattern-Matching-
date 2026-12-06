"""Deterministic benchmark inputs (fixed seeds, no use of Python's hash()).

Symbols are single characters chr(0x100 + i), so every input is an ordinary
``str``: it works with every algorithm, and the independent ``str.find`` oracle
can check the exact-matching results.  (Code points 0x100..0x9C40 are far below
the surrogate range, so up to ~39,000 distinct symbols are available.)

Pattern/text shapes for matching benchmarks  (m = pattern length, n = text length)

    all-equal                   P = s0 s0 ... s0        T = s0 s0 ... s0
    all-distinct/periodic-text  P = s0 s1 ... s(m-1)    T = P repeated to length n
    all-distinct/random-text    P = s0 s1 ... s(m-1)    T = random over 2m symbols
    periodic                    P = (s0 s1 s2)* to m    T = (s0 s1 s2)* to n
    random-4                    P, T random over 4 symbols
    random-26                   P, T random over 26 symbols

They are chosen to cover easy and hard cases for BOTH families of algorithms:
all-equal and periodic inputs make the naive algorithms do O(n*m) work and make
the parameterized KMP take the cheap "repeat" branch of Compare; all-distinct
patterns force the expensive "new symbol" branch of Compare on every step.
"""

import random
import zlib

BASE_SEED = 20261204          # change this one number to get a different, still fixed, family

MATCH_SHAPES = [
    "all-equal",
    "all-distinct/periodic-text",
    "all-distinct/random-text",
    "periodic",
    "random-4",
    "random-26",
]

TABLE_SHAPES = [              # shapes for the stand-alone build_A benchmark
    "all-distinct",
    "all-equal",
    "periodic",
    "random-4",
    "random-26",
    "unhashable-fallback",
]


def sym(i: int) -> str:
    return chr(0x100 + i)


def cell_seed(*key) -> int:
    """A reproducible seed for one benchmark cell (crc32 is stable across runs)."""
    return BASE_SEED + zlib.crc32("|".join(map(str, key)).encode("utf-8"))


def _random_string(rng: random.Random, length: int, sigma: int) -> str:
    return "".join(sym(rng.randrange(sigma)) for _ in range(length))


def _cycle(unit: str, length: int) -> str:
    return (unit * (length // len(unit) + 1))[:length]


def make_match_case(shape: str, n: int, m: int):
    """Return (pattern, text, seed) for one cell.  Requires 1 <= m <= n."""
    if not 1 <= m <= n:
        raise ValueError("need 1 <= m <= n")
    seed = cell_seed("match", shape, n, m)
    rng = random.Random(seed)
    if shape == "all-equal":
        return sym(0) * m, sym(0) * n, seed
    if shape == "all-distinct/periodic-text":
        pattern = "".join(sym(i) for i in range(m))
        return pattern, _cycle(pattern, n), seed
    if shape == "all-distinct/random-text":
        pattern = "".join(sym(i) for i in range(m))
        return pattern, _random_string(rng, n, max(2 * m, 16)), seed
    if shape == "periodic":
        unit = sym(0) + sym(1) + sym(2)
        return _cycle(unit, m), _cycle(unit, n), seed
    if shape == "random-4":
        return _random_string(rng, m, 4), _random_string(rng, n, 4), seed
    if shape == "random-26":
        return _random_string(rng, m, 26), _random_string(rng, n, 26), seed
    raise ValueError(f"unknown shape {shape!r}")


def make_table_pattern(shape: str, m: int):
    """Return (pattern, seed) for the stand-alone build_A benchmark."""
    seed = cell_seed("table", shape, m)
    rng = random.Random(seed)
    if shape == "all-distinct":
        return "".join(sym(i) for i in range(m)), seed
    if shape == "all-equal":
        return sym(0) * m, seed
    if shape == "periodic":
        return _cycle(sym(0) + sym(1) + sym(2), m), seed
    if shape == "random-4":
        return _random_string(rng, m, 4), seed
    if shape == "random-26":
        return _random_string(rng, m, 26), seed
    if shape == "unhashable-fallback":
        # all-distinct, but every symbol is a list: build_A_fast must fall back
        return [[i] for i in range(m)], seed
    raise ValueError(f"unknown shape {shape!r}")
