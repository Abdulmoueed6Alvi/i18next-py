from __future__ import annotations

from fractions import Fraction

import pytest

from conftest import node_json
from i18next_py import InvalidLocaleError, PluralRules


def test_english() -> None:
    assert PluralRules.select("en", 1) == "one"
    assert PluralRules.select("en", 0) == "other"
    assert PluralRules.select("en", 1.5) == "other"
    assert PluralRules.categories("en") == ["one", "other"]


def test_english_ordinals() -> None:
    expected = {1: "one", 2: "two", 3: "few", 4: "other", 11: "other", 12: "other", 13: "other",
                21: "one", 22: "two", 23: "few", 101: "one", 111: "other"}  # fmt: skip
    for n, cat in expected.items():
        assert PluralRules.select("en", n, type="ordinal") == cat, n


def test_slavic_and_arabic() -> None:
    assert PluralRules.categories("ru") == ["one", "few", "many", "other"]
    assert PluralRules.select("ru", 21) == "one"
    assert PluralRules.select("ru", 22) == "few"
    assert PluralRules.select("ru", 11) == "many"
    assert PluralRules.select("ru", 1.5) == "other"
    assert PluralRules.categories("ar") == ["zero", "one", "two", "few", "many", "other"]
    assert PluralRules.select("ar", 0) == "zero"
    assert PluralRules.select("ar-EG", 11) == "many"


def test_regional_rules_and_fallbacks() -> None:
    assert PluralRules.select("pt-PT", 1) == "one"
    assert PluralRules.select("pt-BR", 0) == "one"
    assert PluralRules.select("pt-PT", 0) == "other"
    assert PluralRules.categories("de-AT") == ["one", "other"]
    assert PluralRules.categories("ja-JP") == ["other"]
    assert PluralRules.categories("xx") == ["one", "other"]


def test_rounds_to_three_fraction_digits_like_intl() -> None:
    assert PluralRules.select("en", 1.0004) == "one"
    assert PluralRules.select("en", 1.0005) == "other"
    assert PluralRules.select("en", Fraction(2, 2)) == "one"


def test_rejects_malformed_tags() -> None:
    with pytest.raises(InvalidLocaleError):
        PluralRules("e")
    with pytest.raises(InvalidLocaleError):
        PluralRules("en--US")


@pytest.mark.usefixtures("require_node")
def test_matches_intl_plural_rules_for_every_cldr_locale() -> None:
    data = node_json("plurals.mjs")
    checked = 0
    for locale, kind, categories, *rest in data["out"]:
        if categories == "ERR":
            with pytest.raises(InvalidLocaleError):
                PluralRules(locale, kind)
            continue
        rules = PluralRules(locale, kind)
        assert " ".join(sorted(rules.category_list())) == categories, f"{locale} {kind} categories"
        mine = [rules.select_category(n) for n in data["nums"]]
        assert mine == rest[0].split(","), f"{locale} {kind}"
        checked += 1
    assert checked > 1500
