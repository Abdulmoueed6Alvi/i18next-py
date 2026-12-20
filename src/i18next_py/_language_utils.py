"""Language code handling: formatting, fallbacks and the lookup order ("de-AT" -> "de" -> fallbacks)."""

from __future__ import annotations

from typing import Any

from . import _js as js
from . import _utils as utils
from ._js import UNDEFINED
from .locale import InvalidLocaleError, canonicalize


class LanguageUtils:
    def __init__(self, options: dict[str, Any], logger: Any) -> None:
        self.options = options
        self.logger = logger.create("languageUtils")
        self._formatted: dict[str, str] = {}
        self._hierarchy_cache: dict[Any, list[str]] = {}
        self._cached_fallback: Any = UNDEFINED

    def supported_lngs(self) -> Any:
        return self.options.get("supportedLngs") or False

    def clear_cache(self) -> None:
        self._formatted.clear()
        self._hierarchy_cache.clear()

    def get_script_part_from_code(self, code: Any) -> Any:
        code = utils.cleaned_code(code)
        if not isinstance(code, str) or "-" not in code:
            return None
        p = code.split("-")
        if len(p) == 2:
            return None
        p.pop()
        if p[-1].lower() == "x":
            return None
        return self.format_language_code("-".join(p))

    def get_language_part_from_code(self, code: Any) -> Any:
        code = utils.cleaned_code(code)
        if not isinstance(code, str) or code == "":
            return code
        if "-" not in code:
            return self.format_language_code(code)
        return self.format_language_code(code.split("-")[0])

    def format_language_code(self, code: Any) -> Any:
        if not isinstance(code, str):
            return code
        found = self._formatted.get(code)
        if found is not None:
            return found
        if len(self._formatted) >= 1000:
            self._formatted.clear()
        found = self._formatted[code] = self._format_uncached(code)
        return found

    def is_supported_code(self, code: Any) -> bool:
        if self.options.get("load") == "languageOnly" or self.options.get("nonExplicitSupportedLngs"):
            code = self.get_language_part_from_code(code)
        lst = self.supported_lngs()
        if not lst or (hasattr(lst, "__len__") and len(lst) == 0):
            return True
        if not isinstance(lst, list):
            return bool(code in lst)
        formatted = self.format_language_code(code)
        return any(self.format_language_code(l) == formatted for l in lst)

    def get_best_match_from_codes(self, codes: Any) -> Any:
        if not js.present(codes):
            return None
        found = None
        for code in codes:
            if found:
                break
            cleaned = self.format_language_code(code)
            if not js.present(self.options.get("supportedLngs")) or self.is_supported_code(cleaned):
                found = cleaned
        if not found and js.present(self.options.get("supportedLngs")):
            for code in codes:
                if found:
                    break
                sc_only = self.get_script_part_from_code(code)
                if self.is_supported_code(sc_only):
                    found = sc_only
                    continue
                lng_only = self.get_language_part_from_code(code)
                if self.is_supported_code(lng_only):
                    found = lng_only
                    continue
                lng_text = js.rstr(lng_only)
                for l in (self.format_language_code(x) for x in self.options["supportedLngs"]):
                    if l == lng_only:
                        found = l
                        break
                    if "-" not in l and "-" not in lng_text:
                        continue
                    if "-" in l and "-" not in lng_text and l[: l.index("-")] == lng_only:
                        found = l
                        break
        if not found:
            fb = self.get_fallback_codes(self.options.get("fallbackLng"))
            found = fb[0] if fb else None
        return found

    def get_fallback_codes(self, fallbacks: Any, code: Any = None) -> list[Any]:
        if not js.truthy(fallbacks):
            return []
        if callable(fallbacks):
            fallbacks = fallbacks(code)
        if isinstance(fallbacks, str):
            fallbacks = [fallbacks]
        if isinstance(fallbacks, list):
            return fallbacks
        if not isinstance(fallbacks, dict):
            return []

        def own(k: Any) -> Any:
            return fallbacks.get(k) if isinstance(k, str) and k in fallbacks else None

        if code is None or code is False:
            return own("default") or []
        found = own(code)
        if not js.truthy(found):
            found = own(self.get_script_part_from_code(code))
        if not js.truthy(found):
            found = own(self.format_language_code(code))
        if not js.truthy(found):
            found = own(self.get_language_part_from_code(code))
        if not js.truthy(found):
            found = own("default")
        if isinstance(found, str):
            found = [found]
        return found or []

    def to_resolve_hierarchy(self, code: Any, fallback_code: Any = UNDEFINED) -> list[Any]:
        fallback = self.options.get("fallbackLng")
        fallback_key = "|".join(map(str, fallback)) if isinstance(fallback, list) else fallback
        if not js.strict_equal(fallback_key, self._cached_fallback) or callable(fallback):
            self._hierarchy_cache = {}
            self._cached_fallback = fallback_key
        cacheable = (
            isinstance(code, str)
            and (fallback_code is UNDEFINED or fallback_code is False or isinstance(fallback_code, str))
            and not (fallback_code is UNDEFINED and callable(fallback))
            and not isinstance(fallback_key, dict)
        )
        cache_key = (code, "\0undefined" if fallback_code is UNDEFINED else fallback_code) if cacheable else None
        if cache_key is not None and cache_key in self._hierarchy_cache:
            return list(self._hierarchy_cache[cache_key])

        source = [] if fallback_code is False else fallback_code
        if not js.truthy(source):
            source = self.options.get("fallbackLng") or []
        fallbacks = self.get_fallback_codes(source, code)
        codes: list[Any] = []

        def add(c: Any) -> None:
            if not js.truthy(c):
                return
            if self.is_supported_code(c):
                codes.append(c)
            else:
                self.logger.warn(f"rejecting language code not found in supportedLngs: {c}")

        load = self.options.get("load")
        if isinstance(code, str) and ("-" in code or "_" in code):
            if load != "languageOnly":
                add(self.format_language_code(code))
            if load not in ("languageOnly", "currentOnly"):
                add(self.get_script_part_from_code(code))
            if load != "currentOnly":
                add(self.get_language_part_from_code(code))
        elif isinstance(code, str):
            add(self.format_language_code(code))
        for fc in fallbacks:
            formatted = self.format_language_code(fc)
            if formatted not in codes:
                add(formatted)
        if cache_key is not None:
            if len(self._hierarchy_cache) >= 1000:
                self._hierarchy_cache = {}
            self._hierarchy_cache[cache_key] = codes
            return list(codes)
        return codes

    def _format_uncached(self, code: str) -> str:
        has_subtags = "-" in code
        if has_subtags or self.options.get("cleanCode") is not False:
            try:
                canonical: str | None = canonicalize(code)
            except InvalidLocaleError:
                canonical = None
            if canonical and (has_subtags or canonical.lower() == code.lower()):
                return canonical.lower() if self.options.get("lowerCaseLng") else canonical
            if canonical:
                return code.lower()
        if self.options.get("lowerCaseLng") or (self.options.get("cleanCode") and not has_subtags):
            return code.lower()
        return code
