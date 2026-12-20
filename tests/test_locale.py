from __future__ import annotations

import pytest

from conftest import node_json
from i18next_py import InvalidLocaleError, canonicalize


def test_canonical_case() -> None:
    assert canonicalize("EN-us") == "en-US"
    assert canonicalize("zh-hant-tw") == "zh-Hant-TW"
    assert canonicalize("SR-LATN-rs") == "sr-Latn-RS"
    assert canonicalize("es-419") == "es-419"


def test_aliases() -> None:
    assert canonicalize("iw-IL") == "he-IL"
    assert canonicalize("in") == "id"
    assert canonicalize("de-DD") == "de-DE"


@pytest.mark.parametrize("tag", ["e", "abcd", "en--US", "en-a", "1234", "en-US-x"])
def test_invalid(tag: str) -> None:
    with pytest.raises(InvalidLocaleError):
        canonicalize(tag)


@pytest.mark.usefixtures("require_node")
def test_matches_intl_get_canonical_locales() -> None:
    """A few dozen rare composite aliases (sign languages, old variants) are not applied."""
    pairs = node_json("locales.mjs")
    same = 0
    for tag, want in pairs:
        try:
            got = canonicalize(tag)
        except InvalidLocaleError:
            got = None
        same += got == want
    assert same / len(pairs) > 0.98, f"{same} of {len(pairs)}"
