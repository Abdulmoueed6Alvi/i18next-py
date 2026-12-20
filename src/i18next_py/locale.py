"""What i18next gets from ``Intl.getCanonicalLocales``: a check that a language tag is
well formed, canonical letter case, and the common language and region aliases."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib import resources
from typing import Any


class InvalidLocaleError(ValueError):
    """A language tag that Intl would reject (a RangeError in JavaScript)."""


@lru_cache(maxsize=1)
def data() -> dict[str, Any]:
    """The bundled CLDR plural rules and alias tables."""
    text = resources.files("i18next_py").joinpath("data/plurals.json").read_text(encoding="utf-8")
    return json.loads(text)  # type: ignore[no-any-return]


_LANGUAGE = re.compile(r"\A(?:[a-z]{2,3}|[a-z]{5,8})\Z", re.I | re.A)
_SCRIPT = re.compile(r"\A[a-z]{4}\Z", re.I | re.A)
_REGION = re.compile(r"\A(?:[a-z]{2}|[0-9]{3})\Z", re.I | re.A)
_VARIANT = re.compile(r"\A(?:[a-z0-9]{5,8}|[0-9][a-z0-9]{3})\Z", re.I | re.A)
_SINGLETON = re.compile(r"\A[0-9a-wy-z]\Z", re.I | re.A)
_EXT_PART = re.compile(r"\A[a-z0-9]{2,8}\Z", re.I | re.A)
_PRIVATE_PART = re.compile(r"\A[a-z0-9]{1,8}\Z", re.I | re.A)


def canonicalize(tag: Any) -> str:
    """``Intl.getCanonicalLocales(tag)[0]``; raises InvalidLocaleError where Intl would throw."""
    if not isinstance(tag, str) or tag == "":
        raise InvalidLocaleError(f"invalid language tag: {tag!r}")
    parts = tag.split("-")
    language = parts.pop(0)
    if not _LANGUAGE.match(language):
        raise InvalidLocaleError(f"invalid language tag: {tag!r}")
    language = language.lower()
    script = region = None
    if parts and _SCRIPT.match(parts[0]):
        script = parts.pop(0).capitalize()
    if parts and _REGION.match(parts[0]):
        region = parts.pop(0).upper()
    variants: list[str] = []
    while parts and _VARIANT.match(parts[0]):
        variants.append(parts.pop(0).lower())
    if len(set(variants)) != len(variants):
        raise InvalidLocaleError(f"duplicate variant in {tag!r}")
    extensions = _parse_extensions(parts, tag)

    alias_to = data()["languageAliases"].get(language)
    if alias_to:
        alias_parts = alias_to.split("-")
        language = alias_parts.pop(0)
        for p in alias_parts:
            if _SCRIPT.match(p):
                script = script or p
            elif _REGION.match(p):
                region = region or p
    if region:
        region = data()["regionAliases"].get(region, region)
    out = [language, script, region, *sorted(variants), *extensions]
    return "-".join(p for p in out if p)


def _parse_extensions(parts: list[str], tag: str) -> list[str]:
    out: list[str] = []
    seen: list[str] = []
    while parts:
        singleton = parts.pop(0)
        if singleton.lower() == "x":
            if not parts or not all(_PRIVATE_PART.match(p) for p in parts):
                raise InvalidLocaleError(f"invalid private use in {tag!r}")
            out += ["x", "-".join(p.lower() for p in parts)]
            parts.clear()
            break
        if not _SINGLETON.match(singleton):
            raise InvalidLocaleError(f"invalid language tag: {tag!r}")
        singleton = singleton.lower()
        if singleton in seen:
            raise InvalidLocaleError(f"duplicate extension in {tag!r}")
        seen.append(singleton)
        body: list[str] = []
        while parts and _EXT_PART.match(parts[0]):
            body.append(parts.pop(0).lower())
        if not body:
            raise InvalidLocaleError(f"empty extension in {tag!r}")
        out.append("-".join([singleton, *body]))
    return out


def is_valid(tag: Any) -> bool:
    try:
        canonicalize(tag)
    except InvalidLocaleError:
        return False
    return True
