"""Runs "{{value, format(options)}}" formats.

i18next's built-in formats use the browser's Intl API, which Python does not have, so
register the ones you use with add() or add_cached()."""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from typing import Any

from . import _js as js
from . import _utils as utils
from ._js import UNDEFINED


class Formatter:
    def __init__(self, logger: Any, options: dict[str, Any] | None = None) -> None:
        options = options or {}
        self.logger = logger.create("formatter")
        sep = js.get(options.get("interpolation") or {}, "formatSeparator")
        self.format_separator = sep if isinstance(sep, str) and sep != "" else ","
        self.formats: dict[str, Callable[[Any, Any, dict[str, Any]], Any]] = {}

    def add(self, name: str, fn: Callable[[Any, Any, dict[str, Any]], Any]) -> None:
        """fn(value, lng, options) returns the formatted value."""
        self.formats[str(name).lower().strip()] = fn

    def add_cached(self, name: str, factory: Callable[[Any, dict[str, Any]], Callable[[Any], Any]]) -> None:
        """factory(lng, options) returns a function that formats one value; it is cached
        per language and options."""
        cache: dict[str, Callable[[Any], Any]] = {}

        def run(value: Any, lng: Any, options: dict[str, Any]) -> Any:
            key_options = options
            ikey = options.get("interpolationkey")
            if ikey and js.get(options, ikey) is not UNDEFINED:
                key_options = {**options, ikey: None}
            plain = {k: v for k, v in key_options.items() if not callable(v)}
            key = f"{js.rstr(lng)}{js.to_json(plain)}"
            fn = cache.get(key)
            if fn is None:
                if len(cache) >= 1000:
                    cache.pop(next(iter(cache)))
                fn = cache[key] = factory(utils.cleaned_code(lng), options)
            return fn(value)

        self.formats[str(name).lower().strip()] = run

    def format(self, value: Any, fmt: Any, lng: Any, options: dict[str, Any] | None = None) -> Any:
        options = options or {}
        if not js.truthy(fmt) or js.is_nullish(value):
            return value
        memo = value
        for f in utils.split_formats(fmt, self.format_separator):
            name, format_options = self.parse_format(f)
            fn = self.formats.get(name)
            if fn is None:
                self.logger.warn(f"there was no format function for {name}")
                continue
            try:
                params = js.get(options, "formatParams")
                val_options = (
                    js.get(params, js.rstr(options.get("interpolationkey"))) if js.is_object(params) else UNDEFINED
                )
                if not isinstance(val_options, dict):
                    val_options = {}
                val_options = {str(k): v for k, v in val_options.items()}
                candidates = [
                    val_options.get("locale"),
                    val_options.get("lng"),
                    options.get("locale"),
                    options.get("lng"),
                    lng,
                ]
                lng_used = next((x for x in candidates if js.truthy(x)), None)
                memo = fn(memo, lng_used, {**format_options, **options, **val_options})
            except Exception as e:  # noqa: BLE001 - a failing format keeps the value, as in i18next
                self.logger.warn(str(e))
        return memo

    def parse_format(self, text: str) -> tuple[str, dict[str, Any]]:
        """ "currency(EUR)" -> ("currency", {"currency": "EUR"}); "number(minimumFractionDigits: 2)"."""
        trimmed = text.strip()
        name = trimmed.lower()
        options: dict[str, Any] = {}
        open_at = trimmed.find("(")
        if open_at >= 0:
            name = trimmed[:open_at].lower().strip()
            close = trimmed.rfind(")")
            opt_str = trimmed[open_at + 1 : close] if close > open_at else trimmed[open_at + 1 :]
            if name == "currency" and ":" not in opt_str:
                options["currency"] = opt_str.strip()
            elif name == "relativetime" and ":" not in opt_str:
                options["range"] = opt_str.strip()
            else:
                for opt in opt_str.split(";"):
                    if opt == "":
                        continue
                    key, *rest = opt.split(":")
                    val = re.sub(r"\A'+|'+\Z", "", ":".join(rest).strip())
                    k = key.strip()
                    if not js.truthy(options.get(k)):
                        options[k] = val
                    if val == "false":
                        options[k] = False
                    if val == "true":
                        options[k] = True
                    if js.to_number(val) is not None and val.strip() != "":
                        num = js.parse_float(val)
                        options[k] = math.nan if num is None else js.tidy_number(num)
        return name, options
