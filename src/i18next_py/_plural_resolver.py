"""Picks the plural suffix (_one, _few, _ordinal_two, ...) for a language and count."""

from __future__ import annotations

import re
from typing import Any

from . import _js as js
from . import _utils as utils
from .locale import InvalidLocaleError
from .plural_rules import ORDER, PluralRules


class _DummyRule:
    """Used when the language code is not a valid tag (like i18next's dummyRule)."""

    def select_category(self, count: Any) -> str:
        return "one" if count == 1 and not isinstance(count, bool) else "other"

    def category_list(self) -> list[str]:
        return ["one", "other"]


DUMMY = _DummyRule()


class PluralResolver:
    def __init__(self, language_utils: Any, options: dict[str, Any], logger: Any) -> None:
        self.language_utils = language_utils
        self.options = options
        self.logger = logger.create("pluralResolver")
        self._cache: dict[tuple[str, str], Any] = {}

    def clear_cache(self) -> None:
        self._cache.clear()

    def rule(self, code: Any, options: dict[str, Any] | None = None) -> Any:
        options = options or {}
        # Intl.PluralRules(undefined) uses the default locale (en in Node).
        code = "en" if js.is_nullish(code) else str(code)
        cleaned = utils.cleaned_code("en" if code == "dev" else code)
        kind = "ordinal" if js.truthy(options.get("ordinal")) else "cardinal"
        key = (cleaned, kind)
        if key in self._cache:
            return self._cache[key]
        try:
            found: Any = PluralRules.for_locale(cleaned, kind)
        except InvalidLocaleError:
            if not re.search(r"-|_", code):
                return DUMMY
            return self.rule(self.language_utils.get_language_part_from_code(code), options)
        if len(self._cache) >= 1000:
            self._cache = {}
        self._cache[key] = found
        return found

    def needs_plural(self, code: Any, options: dict[str, Any] | None = None) -> bool:
        return len(self.rule(code, options).category_list()) > 1

    def get_plural_forms_of_key(self, code: Any, key: str, options: dict[str, Any] | None = None) -> list[str]:
        return [f"{key}{s}" for s in self.get_suffixes(code, options)]

    def get_suffixes(self, code: Any, options: dict[str, Any] | None = None) -> list[str]:
        options = options or {}
        prepend = js.rstr(self.options.get("prepend"))
        ordinal = js.truthy(options.get("ordinal"))
        cats = sorted(self.rule(code, options).category_list(), key=ORDER.index)
        return [f"{prepend}{f'ordinal{prepend}' if ordinal else ''}{c}" for c in cats]

    def get_suffix(self, code: Any, count: Any, options: dict[str, Any] | None = None) -> str:
        options = options or {}
        prepend = js.rstr(self.options.get("prepend"))
        ordinal = js.truthy(options.get("ordinal"))
        if count is None:
            count = 0
        elif count is True:
            count = 1
        elif count is False:
            count = 0
        return f"{prepend}{f'ordinal{prepend}' if ordinal else ''}{self.rule(code, options).select_category(count)}"
