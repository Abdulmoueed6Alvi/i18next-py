"""Ports of the helpers at the top of i18next's source (getPath, deepFind, ...)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from . import _js as js
from ._js import UNDEFINED

ENTITY_MAP = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}
LOOKS_LIKE_PATH_CHARS = [" ", ",", "?", "!", ";"]
MAX_JOINED_SEGMENTS = 100
_SAFE_LANGUAGE_CODE = re.compile(r"\A[A-Za-z0-9_@.-]{1,128}\Z")


def clean_key(key: Any) -> Any:
    return key.replace("###", ".") if isinstance(key, str) and "###" in key else key


def split_path(path: Any) -> Any:
    if not isinstance(path, str):
        return path
    return path.split(".")


def last_of_path(obj: Any, path: Any, create: bool = False) -> tuple[Any, str | None]:
    """Returns (obj, key); obj is UNDEFINED when the path runs into a leaf."""
    stack = split_path(path)
    index = 0
    while index < len(stack) - 1:
        if not js.is_object(obj):
            return UNDEFINED, None
        key = str(clean_key(stack[index]))
        if create and not js.truthy(js.get(obj, key)) and isinstance(obj, dict):
            js.set_value(obj, key, {})
        value = js.get(obj, key)
        obj = {} if value is UNDEFINED else value
        index += 1
    if not js.is_object(obj):
        return UNDEFINED, None
    return obj, str(clean_key(stack[index]))


def set_path(obj: Any, path: list[str], new_value: Any) -> None:
    target, key = last_of_path(obj, path, create=True)
    if (target is not UNDEFINED and not (isinstance(target, list) and key == "length")) or len(path) == 1:
        if target is not UNDEFINED:
            js.set_value(target, key, new_value)
        return
    last_key = path[-1]
    prefix = path[:-1]
    last_obj, last_k = last_of_path(obj, prefix, create=True)
    while last_obj is UNDEFINED and prefix:
        last_key = f"{prefix[-1]}.{last_key}"
        prefix = prefix[:-1]
        last_obj, last_k = last_of_path(obj, prefix, create=True)
        if js.is_object(last_obj) and js.get(last_obj, f"{last_k}.{last_key}") is not UNDEFINED:
            last_obj = UNDEFINED
    if last_obj is not UNDEFINED:
        js.set_value(last_obj, f"{last_k}.{last_key}", new_value)


def get_path(obj: Any, path: Any) -> Any:
    target, key = last_of_path(obj, path)
    if target is UNDEFINED:
        return UNDEFINED
    return js.get(target, key)


def get_path_with_defaults(data: Any, default_data: Any, key: Any) -> Any:
    value = get_path(data, key)
    if value is not UNDEFINED:
        return value
    return get_path(default_data, key)


def is_leaf(value: Any) -> bool:
    return not js.is_object(value)


def deep_extend(target: Any, source: Any, overwrite: bool) -> Any:
    for prop in js.keys(source):
        if prop in ("__proto__", "constructor"):
            continue
        source_value = js.get(source, prop)
        if js.own(target, prop):
            target_value = js.get(target, prop)
            if is_leaf(target_value) or is_leaf(source_value):
                if overwrite:
                    js.set_value(target, prop, source_value)
            else:
                deep_extend(target_value, source_value, overwrite)
        else:
            js.set_value(target, prop, source_value)
    return target


_REGEX_SPECIAL = re.compile(r"[\-\[\]/{}()*+?.\\^$|]")


def regex_escape(text: str) -> str:
    return _REGEX_SPECIAL.sub(lambda m: "\\" + m.group(0), text)


_ENTITY_RE = re.compile(r"[&<>\"']")


def escape(data: Any) -> Any:
    if not isinstance(data, str):
        return data
    return _ENTITY_RE.sub(lambda m: ENTITY_MAP[m.group(0)], data)


def looks_like_object_path(key: str, ns_separator: Any, key_separator: Any) -> bool:
    ns_sep = ns_separator if isinstance(ns_separator, str) else ""
    key_sep = key_separator if isinstance(key_separator, str) else ""
    possible = [c for c in LOOKS_LIKE_PATH_CHARS if c not in ns_sep and c not in key_sep]
    if not possible:
        return True
    regexp = re.compile("|".join(re.escape(c) for c in possible))
    matched = not regexp.search(key)
    if not matched:
        ki = 0 if key_sep == "" else key.find(key_sep)
        if ki > 0 and not regexp.search(key[:ki]):
            matched = True
    return matched


def deep_find(obj: Any, path: str, key_separator: Any = ".") -> Any:
    if not js.truthy(obj):
        return UNDEFINED
    direct = js.get(obj, path)
    if js.truthy(direct):
        return direct
    if not (isinstance(key_separator, str) and key_separator != ""):
        return js.get(obj, path)
    tokens = path.split(key_separator)
    if len(tokens) > MAX_JOINED_SEGMENTS:
        return js.get(obj, path)
    current = obj
    i = 0
    while i < len(tokens):
        if not js.is_object(current):
            return UNDEFINED
        nxt = UNDEFINED
        next_path = ""
        j = i
        while j < len(tokens):
            if j != i:
                next_path += key_separator
            next_path += tokens[j]
            nxt = js.get(current, next_path)
            if nxt is not UNDEFINED:
                if (isinstance(nxt, str) or js.is_number(nxt) or isinstance(nxt, bool)) and j < len(tokens) - 1:
                    j += 1
                    continue
                i += j - i + 1
                break
            j += 1
        current = nxt
        if j >= len(tokens) and nxt is UNDEFINED:
            break
    return current


def cleaned_code(code: Any) -> Any:
    return code.replace("_", "-") if isinstance(code, str) else code


def _is_space(char: str | None) -> bool:
    return char in (" ", "\t", "\n", "\r")


def has_unclosed_paren(text: str) -> bool:
    depth = 0
    quoted = False
    prev = ""
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if quoted:
            if c == "'":
                j = i + 1
                while j < n and _is_space(text[j]):
                    j += 1
                if j < n and text[j] in (")", ";"):
                    quoted = False
                    prev = c
        elif c == "'" and prev in ("(", ":", ";"):
            quoted = True
        else:
            if c == "(":
                depth += 1
            elif c == ")" and depth > 0:
                depth -= 1
            if not _is_space(c):
                prev = c
        i += 1
    return depth > 0


def split_formats(text: str, separator: str) -> list[str]:
    raw = text.split(separator)
    formats: list[str] = []
    i = 0
    while i < len(raw):
        f = raw[i]
        while has_unclosed_paren(f) and i + 1 < len(raw):
            i += 1
            f = f"{f}{separator}{raw[i]}"
        formats.append(f)
        i += 1
    return formats


def is_safe_language_code(code: Any) -> bool:
    return (
        isinstance(code, str)
        and _SAFE_LANGUAGE_CODE.match(code) is not None
        and ".." not in code
        and code not in ("__proto__", "constructor", "prototype")
    )


def deep_stringify(value: Any) -> Any:
    """A deep copy with string keys, like JSON.parse(JSON.stringify(data)) for plain data."""
    if isinstance(value, Mapping):
        return {str(k): deep_stringify(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [deep_stringify(v) for v in value]
    return value
