"""Map a number to a CLDR plural category.

The rules are data (``plural_rules.py``, CLDR 49); this module evaluates them. No I/O. A language without a rule uses the
English one/other split.
"""

from __future__ import annotations

import math
import re
from decimal import Decimal
from functools import lru_cache

from .locale_code import base_language
from .plural_rules import PLURAL_RULES

__all__ = ["cldr_categories", "plural_operands", "plural_category", "sample_numbers"]

_ORDER = ("zero", "one", "two", "few", "many", "other")
#: ``n % 100 != 11..19,71``: operand, modulus, "is" or "is not", list of numbers and ranges.
_RELATION = re.compile(r"([nivft])(?: % (\d+))? (!?=) ([\d.,]+)")
#: Portuguese outside Brazil follows the European rule.
_REGION_AS = {"pt-ao": "pt-pt", "pt-mz": "pt-pt"}


def plural_operands(n: int | float) -> tuple[int, int]:
    """Return ``(i, v)``: absolute integer digits, and visible fraction digits."""
    i, v, _f = _digits(n)
    return i, v


def _digits(n: int | float) -> tuple[int, int, int]:
    """CLDR operands ``i``, ``v`` and ``f`` (the fraction digits as a number). Trailing zeros are not visible."""
    if isinstance(n, bool) or not isinstance(n, (int, float)):
        raise TypeError(f"plural operand must be a number, got {n!r}")
    if isinstance(n, int):
        return abs(n), 0, 0
    if not math.isfinite(n):
        return 0, 0, 0
    # Decimal parses exponent notation (1e-7, 1.5e-07) into visible digits.
    dec = abs(Decimal(repr(float(n))).normalize())
    exp = dec.as_tuple().exponent
    v = max(0, -exp) if isinstance(exp, int) else 0
    return int(dec), v, int((dec - int(dec)).scaleb(v))


_Relation = tuple[str, int, bool, tuple[tuple[int, int], ...]]


@lru_cache(maxsize=None)
def _parsed(rule: str) -> tuple[tuple[_Relation, ...], ...]:
    """``a and b or c`` as a list of alternatives, each a list of relations that must all hold."""
    out = []
    for alternative in rule.split(" or "):
        relations = []
        for part in alternative.split(" and "):
            m = _RELATION.fullmatch(part.strip())
            if m is None:
                raise ValueError(f"unknown plural rule: {part!r}")
            ranges = []
            for item in m.group(4).split(","):
                low, _dots, high = item.partition("..")
                ranges.append((int(low), int(high or low)))
            relations.append((m.group(1), int(m.group(2) or 0), m.group(3) == "=", tuple(ranges)))
        out.append(tuple(relations))
    return tuple(out)


def _rules(locale: str | None) -> dict[str, str]:
    code = (locale or "en").replace("_", "-").lower()
    code = _REGION_AS.get(code, code)
    found = PLURAL_RULES.get(code)
    if found is None:
        found = PLURAL_RULES.get(base_language(code).lower())
    return PLURAL_RULES["en"] if found is None else found


def cldr_categories(locale: str | None) -> tuple[str, ...]:
    """The plural categories of *locale* in CLDR order."""
    rules = _rules(locale)
    return tuple(c for c in _ORDER if c in rules or c == "other")


def plural_category(locale: str, n: int | float) -> str:
    """CLDR plural category for *n* in *locale*."""
    i, v, f = _digits(n)
    # ``n`` with a fraction equals no whole number: -1 matches nothing the rules list.
    operands = {"n": i if v == 0 else -1, "i": i, "v": v, "f": f, "t": f}
    for category, rule in _rules(locale).items():
        for alternative in _parsed(rule):
            if all(_holds(operands[name], mod, wanted, ranges) for name, mod, wanted, ranges in alternative):
                return category
    return "other"


def _holds(value: int, mod: int, wanted: bool, ranges: tuple[tuple[int, int], ...]) -> bool:
    if value >= 0 and mod:
        value %= mod
    return any(low <= value <= high for low, high in ranges) is wanted


@lru_cache(maxsize=None)
def _samples(locale: str) -> tuple[int | float, ...]:
    """The smallest everyday number of each category, whole numbers first."""
    left = set(cldr_categories(locale))
    out: list[int | float] = []
    for n in (*range(1, 21), 0, 100, 1.5):
        category = plural_category(locale, n)
        if category in left:
            left.discard(category)
            out.append(n)
    return tuple(out)


def sample_numbers(locale: str) -> list[int | float]:
    """Numbers that exercise the categories a reviewer should see."""
    lang = base_language((locale or "en").replace("_", "-")).lower() or "en"
    if lang == "ar":
        return [0, 1, 2, 3, 11, 100]
    if cldr_categories(locale) == ("other",):
        return [1, 5]
    return list(_samples(locale or "en"))
