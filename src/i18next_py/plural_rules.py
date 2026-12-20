"""CLDR plural rules, picked the way ``Intl.PluralRules`` picks them in Node.

PluralRules.select("ru", 3)                     # "few"
PluralRules.select("en", 2, type="ordinal")     # "two"
PluralRules.categories("ar")                    # ["zero", "one", "two", "few", "many", "other"]
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Any

from . import _js as js
from .locale import canonicalize, data

ORDER = ["zero", "one", "two", "few", "many", "other"]


@dataclass(frozen=True)
class _Operands:
    n: Fraction | int
    i: int
    v: int
    w: int
    f: int
    t: int
    e: int

    @classmethod
    def of(cls, number: Any) -> _Operands | None:
        """The CLDR operands of a number as Intl.PluralRules sees it (at most 3 fraction digits)."""
        if isinstance(number, bool) or not isinstance(number, (int, float, Fraction, Decimal)):
            return None
        if isinstance(number, (Fraction, Decimal)):
            number = float(number)
        if isinstance(number, int) and abs(number) > 2**53:
            number = float(number)
        if isinstance(number, int):
            exact = Fraction(abs(number))
        else:
            if not math.isfinite(number):
                return None
            if number == 0:
                return cls(0, 0, 0, 0, 0, 0, 0)
            digits, point = js.shortest_digits(abs(number))
            scale = len(digits) - point
            exact = Fraction(int(digits), 10**scale) if scale > 0 else Fraction(int(digits) * 10 ** (-scale))
        rounded = Fraction(math.floor(exact * 1000 + Fraction(1, 2)), 1000)
        whole = math.floor(rounded)
        thousandths = int((rounded - whole) * 1000)
        frac = "" if thousandths == 0 else f"{thousandths:03d}".rstrip("0")
        i = whole % (10**18)  # ICU keeps only the lowest 18 integer digits for i
        f = int(frac) if frac else 0
        n: Fraction | int = whole if frac == "" else rounded
        return cls(n, i, len(frac), len(frac), f, f, 0)


_RELATION = re.compile(r"\A([niftvwce])\s*(?:%\s*([0-9]+))?\s*(!=|=)\s*(.+)\Z")


class _Rule:
    """One CLDR rule: "n % 10 = 1 and n % 100 != 11 or ..."."""

    def __init__(self, expr: str) -> None:
        self._ors: list[list[tuple[str, int | None, bool, list[tuple[int, int]]]]] = []
        for and_part in re.split(r"\s+or\s+", expr):
            ands = []
            for rel in re.split(r"\s+and\s+", and_part):
                m = _RELATION.match(rel.strip())
                if not m:
                    raise ValueError(f"unsupported plural rule: {rel}")
                ranges = []
                for item in m.group(4).split(","):
                    lo, _, hi = item.strip().partition("..")
                    ranges.append((int(lo), int(hi or lo)))
                operand = "e" if m.group(1) == "c" else m.group(1)
                ands.append((operand, int(m.group(2)) if m.group(2) else None, m.group(3) == "!=", ranges))
            self._ors.append(ands)

    def matches(self, operands: _Operands) -> bool:
        return any(all(self._relation(rel, operands) for rel in ands) for ands in self._ors)

    @staticmethod
    def _relation(rel: tuple[str, int | None, bool, list[tuple[int, int]]], operands: _Operands) -> bool:
        operand, mod, negate, ranges = rel
        value: Fraction | int = getattr(operands, operand)
        if mod:
            value = value % mod
        integral = value == int(value)
        hit = integral and any(lo <= int(value) <= hi for lo, hi in ranges)
        return not hit if negate else hit


class PluralRules:
    """Plural rules for one locale and type ("cardinal" or "ordinal").

    Raises InvalidLocaleError for a tag Intl.PluralRules would reject."""

    _cache: dict[tuple[str, str], PluralRules] = {}

    def __init__(self, locale: str, type: str = "cardinal") -> None:  # noqa: A002
        self.type = "ordinal" if str(type) == "ordinal" else "cardinal"
        self.locale = canonicalize(str(locale))
        table = data()[self.type]
        self.rule_key = self._find_rules(table)
        rules = table["rules"][self.rule_key]
        self._rules: list[tuple[str, _Rule]] = [
            (str(cat), _Rule(expr)) for cat, expr in rules.items() if cat != "other"
        ]
        self._categories = [c for c in ORDER if c in rules]

    @classmethod
    def for_locale(cls, locale: str, type: str = "cardinal") -> PluralRules:  # noqa: A002
        key = (locale, "ordinal" if str(type) == "ordinal" else "cardinal")
        found = cls._cache.get(key)
        if found is None:
            if len(cls._cache) >= 1000:
                cls._cache.clear()
            found = cls._cache[key] = cls(locale, type)
        return found

    @classmethod
    def select(cls, locale: str, number: Any, type: str = "cardinal") -> str:  # noqa: A002
        return cls.for_locale(locale, type).select_category(number)

    @classmethod
    def categories(cls, locale: str, type: str = "cardinal") -> list[str]:  # noqa: A002
        return cls.for_locale(locale, type).category_list()

    def category_list(self) -> list[str]:
        """Categories in i18next's suffix order (zero, one, two, few, many, other)."""
        return list(self._categories)

    def select_category(self, number: Any) -> str:
        operands = _Operands.of(number)
        if operands is None:
            return "other"
        for category, rule in self._rules:
            if rule.matches(operands):
                return category
        return "other"

    def _find_rules(self, table: dict[str, Any]) -> str:
        base = re.split(r"-[a-wyz0-9]-|-x-", self.locale, flags=re.I)[0]
        if base in table["overrides"]:
            return str(table["overrides"][base])
        parts = base.split("-")
        for n in range(len(parts), 0, -1):
            candidate = "-".join(parts[:n])
            if candidate in table["overrides"]:
                return str(table["overrides"][candidate])
            if candidate != "und" and candidate in table["rules"]:
                return candidate
        return "en"
