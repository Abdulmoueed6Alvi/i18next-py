"""Replaces {{variables}} and resolves $t(nested) keys, as i18next's Interpolator does."""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Callable
from typing import Any

from . import _js as js
from . import _utils as utils
from ._js import UNDEFINED

ANY = "[^\\n\\r\\u2028\\u2029]"


def _reject_constant(name: str) -> Any:
    raise ValueError(f"invalid JSON value {name}")


def _json_parse(text: str) -> Any:
    """JSON.parse: no NaN or Infinity."""
    return json.loads(text, parse_constant=_reject_constant)


class Interpolator:
    def __init__(self, options: dict[str, Any], logger: Any) -> None:
        self.logger = logger.create("interpolator")
        self.options = options
        self.format_fn: Callable[[Any, Any, Any, dict[str, Any]], Any] | None = None
        self.init(options)

    def init(self, options: dict[str, Any]) -> None:
        if not js.present(options.get("interpolation")):
            options["interpolation"] = {"escapeValue": True}
        io = options["interpolation"]

        def get(k: str) -> Any:
            v = js.get(io, k)
            return None if v is UNDEFINED else v

        self.escape_fn: Callable[[Any], Any] = get("escape") or utils.escape
        self.escape_value = True if get("escapeValue") is None else get("escapeValue")
        self.use_raw_value_to_escape = False if get("useRawValueToEscape") is None else get("useRawValueToEscape")
        prefix = get("prefix")
        suffix = get("suffix")
        unescape_suffix = get("unescapeSuffix")
        unescape_prefix = get("unescapePrefix")
        self._prefix = utils.regex_escape(prefix) if js.truthy(prefix) else "\\{\\{"
        self._suffix = utils.regex_escape(suffix) if js.truthy(suffix) else "\\}\\}"
        self.format_separator = get("formatSeparator") if js.truthy(get("formatSeparator")) else ","
        if js.truthy(unescape_suffix):
            self._unescape_prefix = ""
        elif js.truthy(unescape_prefix):
            self._unescape_prefix = utils.regex_escape(unescape_prefix)
        else:
            self._unescape_prefix = "-"
        if self._unescape_prefix != "":
            self._unescape_suffix = ""
        elif js.truthy(unescape_suffix):
            self._unescape_suffix = utils.regex_escape(unescape_suffix)
        else:
            self._unescape_suffix = ""
        self.prefix_text = prefix if js.truthy(prefix) else "{{"
        nesting_prefix = get("nestingPrefix")
        nesting_suffix = get("nestingSuffix")
        self.nesting_prefix_text = nesting_prefix if js.truthy(nesting_prefix) else "$t("
        self._nesting_prefix = utils.regex_escape(self.nesting_prefix_text)
        self._nesting_suffix = utils.regex_escape(nesting_suffix if js.truthy(nesting_suffix) else ")")
        sep = get("nestingOptionsSeparator")
        self.nesting_options_separator = sep if js.truthy(sep) else ","
        max_replaces = get("maxReplaces")
        self.max_replaces = max_replaces if js.truthy(max_replaces) else 1000
        self.always_format = False if get("alwaysFormat") is None else get("alwaysFormat")
        self._build_regexps()

    def reset(self) -> None:
        self.init(self.options)

    def with_options(self, options: dict[str, Any]) -> Interpolator:
        """A copy with per-call interpolation options (t(key, interpolation={...}))."""
        clone = copy.copy(self)
        clone.init(options)
        return clone

    def _build_regexps(self) -> None:
        self.regexp = re.compile(f"{self._prefix}({ANY}+?){self._suffix}")
        self.regexp_unescape = re.compile(
            f"{self._prefix}{self._unescape_prefix}({ANY}+?){self._unescape_suffix}{self._suffix}"
        )
        self.nesting_regexp = re.compile(
            f"{self._nesting_prefix}((?:[^()\"']|\"[^\"]*\"|'[^']*'|\\((?:[^()\"']|\"[^\"]*\"|'[^']*')*\\))*?)"
            f"{self._nesting_suffix}"
        )

    def interpolate(
        self, text: Any, data: Any, lng: Any, options: Any, escape: Callable[[Any], Any] | None = None
    ) -> Any:
        original = text
        default_data = js.get(self.options.get("interpolation") or {}, "defaultVariables")
        if not js.truthy(default_data):
            default_data = {}
        key_separator = self.options.get("keySeparator")
        ignore_json = self.options.get("ignoreJSONStructure", True)

        def handle_format(key: str) -> Any:
            if self.format_separator not in key:
                path = self._deep_find_with_defaults(data, default_data, key, key_separator, ignore_json)
                if self.always_format:
                    return self._call_format(path, None, lng, self._merge_options(options, data, key))
                return path
            p = key.split(self.format_separator)
            k = p.pop(0).strip()
            f = self.format_separator.join(p).strip()
            value = self._deep_find_with_defaults(data, default_data, k, key_separator, ignore_json)
            return self._call_format(value, f, lng, self._merge_options(options, data, k))

        missing_handler = js.get(options if isinstance(options, dict) else {}, "missingInterpolationHandler")
        if not callable(missing_handler):
            missing_handler = self.options.get("missingInterpolationHandler")
        skip_on_variables = self._option_skip_on_variables(options)
        if isinstance(text, str) and self.prefix_text not in text:
            return text

        if escape is None:

            def escape(val: Any) -> Any:
                return self.escape_fn(val) if self.escape_value else val

            if isinstance(text, str) and self.nesting_prefix_text in text:
                options_regexp = re.compile(f"{utils.regex_escape(self.nesting_options_separator)}[ ]*\\{{")
                out = ""
                last_end = 0
                pos = 0
                while True:
                    nesting = self.nesting_regexp.search(text, pos)
                    if nesting is None:
                        break
                    pos = nesting.end(0)
                    if nesting.end(0) == nesting.start(0):
                        pos += 1
                    inner = nesting.start(0) + len(self.nesting_prefix_text)
                    opts = options_regexp.search(nesting.group(1))
                    start = inner + opts.start(0) + len(opts.group(0)) - 1 if opts else -1
                    end_at = inner + nesting.group(1).rfind("}") + 1
                    if not (start != -1 and end_at > start and not text[start:].startswith(self.prefix_text)):
                        continue
                    out += js.make_string(self.interpolate(text[last_end:start], data, lng, options, escape))
                    out += text[start:end_at]
                    last_end = end_at
                if last_end > 0:
                    return out + js.make_string(self.interpolate(text[last_end:], data, lng, options, escape))
        if not isinstance(text, str):
            return text

        todos: list[tuple[re.Pattern[str], Callable[[Any], Any]]] = [
            (self.regexp_unescape, lambda v: v),
            (self.regexp, escape),
        ]
        unescaped_values: list[tuple[int, int]] = []
        shift = 0
        for regex, safe_value_fn in todos:
            replaces = 0
            last_index = 0
            while True:
                match = regex.search(text, last_index)
                if match is None:
                    break
                match_index = match.start(0)
                match_end = match.end(0)
                at = match_index - shift
                written = next(((s, e) for s, e in unescaped_values if s <= at < e), None)
                if written is not None:
                    last_index = written[1] + shift
                    continue
                matched_var = match.group(1).strip()
                value = handle_format(matched_var)
                last_index = match_end
                if value is UNDEFINED:
                    if callable(missing_handler):
                        temp = missing_handler(text, [match.group(0), match.group(1)], options)
                        value = temp if isinstance(temp, str) else ""
                    elif isinstance(options, dict) and js.own(
                        options, matched_var.split(self.format_separator)[0].strip()
                    ):
                        value = ""
                    elif skip_on_variables:
                        self.logger.once(
                            f"{original}\0{match.group(0)}",
                            "warn",
                            f"missed to pass in variable {matched_var} for interpolating {original}",
                        )
                        continue
                    else:
                        self.logger.warn(f"missed to pass in variable {matched_var} for interpolating {text}")
                        value = ""
                elif not isinstance(value, str) and not self.use_raw_value_to_escape:
                    value = js.make_string(value)
                safe_value = js.make_string(safe_value_fn(value))
                text = text[:match_index] + safe_value + text[match_end:]
                if skip_on_variables:
                    if regex is self.regexp_unescape:
                        unescaped_values.append((match_index, match_index + len(safe_value)))
                    else:
                        shift += len(safe_value) - len(match.group(0))
                    last_index = match_end + len(safe_value) - len(match.group(0))
                else:
                    last_index = 0
                replaces += 1
                if replaces >= self.max_replaces:
                    break
        return text

    def nest(self, text: Any, fc: Callable[[str, dict[str, Any]], Any], options: dict[str, Any]) -> Any:
        """fc(key, options) returns the nested translation."""
        if not isinstance(text, str) or self.nesting_prefix_text not in text:
            return text
        out = ""
        last_end = 0
        pos = 0
        while True:
            match = self.nesting_regexp.search(text, pos)
            if match is None:
                break
            pos = match.end(0)
            if match.end(0) == match.start(0):
                pos += 1
            inner = match.group(1)
            cloned = dict(options)
            replace = cloned.get("replace")
            if isinstance(replace, dict):
                # i18next changes the replace object itself here, so the change shows
                # wherever that object is shared (other calls, returnDetails' usedParams).
                cloned = replace
            cloned["applyPostProcessor"] = False
            cloned.pop("defaultValue", None)
            formatters: list[str] = []
            has_options = re.search(r"\{.*\}", inner, re.S)
            key_end = inner.rfind("}") + 1 if has_options else inner.find(self.format_separator)
            if key_end != -1:
                formatters = [
                    f.strip() for f in utils.split_formats(inner[key_end:], self.format_separator) if f.strip() != ""
                ]
                inner = inner[:key_end]
            key, cloned = self._handle_has_options(inner.strip(), cloned, options)
            value = fc(key, cloned)
            if js.truthy(value) and match.group(0) == text and not isinstance(value, str):
                return value
            if not isinstance(value, str):
                value = js.make_string(value)
            if value == "":
                self.logger.warn(f"missed to resolve {inner} for nesting {text}")
                value = ""
            if formatters:
                fmt_options = {**options, "interpolationkey": inner.strip()}
                value = value.strip()
                for f in formatters:
                    value = self._call_format(value, f, options.get("lng"), fmt_options)
            out += text[last_end : match.start(0)] + js.make_string(value)
            last_end = match.end(0)
        return out + text[last_end:] if last_end > 0 else text

    @staticmethod
    def escape_nesting_options_value(value: Any) -> str:
        return re.sub("[\"'\\\\&<>\\x00-\\x1f]", lambda m: f"\\u{ord(m.group(0)):04x}", js.make_string(value))

    def _option_skip_on_variables(self, options: Any) -> Any:
        if isinstance(options, dict):
            interp = js.get(options, "interpolation")
            per_call = js.get(interp if isinstance(interp, dict) else {}, "skipOnVariables")
        else:
            per_call = UNDEFINED
        if per_call is not UNDEFINED:
            return per_call
        v = js.get(self.options.get("interpolation") or {}, "skipOnVariables")
        return None if v is UNDEFINED else v

    @staticmethod
    def _merge_options(options: Any, data: Any, key: str) -> dict[str, Any]:
        merged = dict(options) if isinstance(options, dict) else {}
        if isinstance(data, dict):
            merged.update({str(k): v for k, v in data.items()})
        merged["interpolationkey"] = key
        return merged

    def _call_format(self, value: Any, fmt: Any, lng: Any, options: dict[str, Any]) -> Any:
        if self.format_fn is None:
            return value
        return self.format_fn(value, fmt, lng, options)

    @staticmethod
    def _deep_find_with_defaults(data: Any, default_data: Any, key: str, key_separator: Any, ignore_json: Any) -> Any:
        path = utils.get_path_with_defaults(data, default_data, key)
        if js.is_nullish(path) and ignore_json and isinstance(key, str):
            sep = "." if key_separator is None else key_separator
            path = utils.deep_find(data, key, sep)
            if path is UNDEFINED:
                path = utils.deep_find(default_data, key, sep)
        return path

    def _handle_has_options(
        self, key: str, inherited: dict[str, Any], options: dict[str, Any]
    ) -> tuple[str, dict[str, Any]]:
        sep = self.nesting_options_separator
        if sep not in key:
            return key, inherited
        pieces = re.split(f"{utils.regex_escape(sep)}[ ]*\\{{", key)
        template = "{" + (pieces[1] if len(pieces) > 1 else "undefined")
        key = pieces[0]
        state = {"options_string": ""}

        def parse(escape: Callable[[Any], Any]) -> Any:
            s = js.make_string(self.interpolate(template, inherited, options.get("lng"), options, escape))
            singles = s.count("'")
            doubles = s.count('"')
            if (singles % 2 == 0 and doubles == 0) or doubles % 2 == 1:
                s = s.replace("'", '"')
            state["options_string"] = s
            return _json_parse(s)

        try:
            parsed = parse(self.escape_nesting_options_value)
            if not isinstance(parsed, dict):
                raise ValueError("not an object")
            verbatim = (
                [k for k in parsed if k.startswith("defaultValue") or k == "joinArrays"] if self.escape_value else []
            )
            if verbatim:
                escaped = parse(lambda v: self.escape_nesting_options_value(self.escape_fn(v)))
                for k in verbatim:
                    parsed[k] = escaped[k]
            cloned = {**inherited, **parsed} if inherited is not None else parsed
        except (ValueError, RecursionError) as e:
            self.logger.warn(f"failed parsing options string in nesting for key {key}", str(e))
            return f"{key}{sep}{state['options_string']}", inherited
        dv = cloned.get("defaultValue")
        if isinstance(dv, str) and self._prefix in dv:
            cloned.pop("defaultValue", None)
        return key, cloned
