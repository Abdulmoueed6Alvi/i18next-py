"""Small helpers that copy JavaScript's rules where i18next depends on them."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from typing import Any


class _Undefined:
    """JavaScript's ``undefined``: a value that is missing, as opposed to ``None`` (null)."""

    _instance: _Undefined | None = None

    def __new__(cls) -> _Undefined:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "UNDEFINED"

    def __bool__(self) -> bool:
        return False

    def __reduce__(self) -> str:
        return "UNDEFINED"


UNDEFINED: Any = _Undefined()

_INDEX = re.compile(r"\A(?:0|[1-9][0-9]*)\Z")


def is_undefined(value: Any) -> bool:
    return value is UNDEFINED


def is_nullish(value: Any) -> bool:
    return value is None or value is UNDEFINED


def is_object(value: Any) -> bool:
    return isinstance(value, (dict, list))


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def truthy(value: Any) -> bool:
    if value is None or value is UNDEFINED or value is False:
        return False
    if isinstance(value, str):
        return value != ""
    if isinstance(value, float):
        return not (value == 0 or math.isnan(value))
    if isinstance(value, int):
        return value != 0
    return True


def strict_equal(a: Any, b: Any) -> bool:
    """``a === b`` for the plain data i18next works with (lists and dicts compare by value)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if is_number(a) and is_number(b):
        return bool(a == b)
    if type(a) is not type(b) and not (isinstance(a, str) and isinstance(b, str)):
        return False
    return bool(a == b)


def get(obj: Any, key: Any) -> Any:
    """``obj[key]`` for a dict or a list; UNDEFINED when absent."""
    key = str(key) if not isinstance(key, str) else key
    if isinstance(obj, dict):
        return obj.get(key, UNDEFINED)
    if isinstance(obj, list):
        if key == "length":
            return len(obj)
        if _INDEX.match(key) and int(key) < len(obj):
            return obj[int(key)]
        return UNDEFINED
    return UNDEFINED


def own(obj: Any, key: Any) -> bool:
    return get(obj, key) is not UNDEFINED


def set_value(obj: Any, key: Any, value: Any) -> Any:
    key = str(key)
    if isinstance(obj, dict):
        obj[key] = value
    elif isinstance(obj, list) and _INDEX.match(key):
        i = int(key)
        if i < len(obj):
            obj[i] = value
        else:
            obj.extend([UNDEFINED] * (i - len(obj)))
            obj.append(value)
    return value


def keys(obj: Any) -> list[str]:
    if isinstance(obj, dict):
        return [str(k) for k in obj]
    if isinstance(obj, list):
        return [str(i) for i in range(len(obj))]
    return []


def make_string(value: Any) -> str:
    """``String(value)``, with null and undefined as "" (i18next's makeString)."""
    if is_nullish(value):
        return ""
    return to_js_string(value)


def to_js_string(value: Any) -> str:
    if isinstance(value, str):
        return value
    if value is None:
        return "null"
    if value is UNDEFINED:
        return "undefined"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return number_to_s(value)
    if isinstance(value, (list, tuple)):
        return ",".join("" if is_nullish(v) else to_js_string(v) for v in value)
    if isinstance(value, Mapping) or hasattr(value, "_is_details"):
        return "[object Object]"
    try:
        from decimal import Decimal
        from fractions import Fraction

        if isinstance(value, (Fraction, Decimal)):
            return number_to_s(float(value))
    except Exception:  # pragma: no cover
        pass
    return str(value)


def shortest_digits(num: float) -> tuple[str, int]:
    """Shortest round-trip digits of a positive float and the decimal point position
    (value = 0.digits * 10**point)."""
    text = repr(num)
    mantissa, _, exp = text.partition("e")
    whole, _, frac = mantissa.partition(".")
    digits = whole + frac
    point = len(whole) + (int(exp) if exp else 0)
    stripped = digits.lstrip("0")
    point -= len(digits) - len(stripped)
    return stripped.rstrip("0"), point


def number_to_s(num: float) -> str:
    """``Number.prototype.toString()`` for a float."""
    if math.isnan(num):
        return "NaN"
    if math.isinf(num):
        return "Infinity" if num > 0 else "-Infinity"
    if num == 0:
        return "0"
    digits, point = shortest_digits(abs(num))
    k = len(digits)
    if k <= point <= 21:
        body = digits + "0" * (point - k)
    elif 0 < point <= 21:
        body = f"{digits[:point]}.{digits[point:]}"
    elif -6 < point <= 0:
        body = "0." + "0" * -point + digits
    else:
        exp = point - 1
        mantissa = digits if k == 1 else f"{digits[0]}.{digits[1:]}"
        body = f"{mantissa}e{'-' if exp < 0 else '+'}{abs(exp)}"
    return "-" + body if num < 0 else body


def to_json(value: Any) -> str:
    """JSON text for cache keys."""
    try:
        return json.dumps(value, separators=(",", ":"), ensure_ascii=False, default=repr)
    except (TypeError, ValueError):
        return repr(value)


_NUMBER = re.compile(r"\A[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
_JS_SPACE = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)


def to_number(text: str) -> float | int | None:
    """``Number(string)``; None when the result would be NaN."""
    s = text.strip(_JS_SPACE)
    if s == "":
        return 0
    if re.fullmatch(r"[+-]?Infinity", s):
        return -math.inf if s.startswith("-") else math.inf
    if re.fullmatch(r"0[xX][0-9a-fA-F]+", s):
        return int(s[2:], 16)
    if re.fullmatch(r"0[oO][0-7]+", s):
        return int(s[2:], 8)
    if re.fullmatch(r"0[bB][01]+", s):
        return int(s[2:], 2)
    if _NUMBER.match(s):
        return float(s)
    return None


def parse_float(text: str) -> float | None:
    """``parseFloat(string)``; None for NaN."""
    s = text.lstrip(_JS_SPACE)
    if re.match(r"[+-]?Infinity", s):
        return -math.inf if s.startswith("-") else math.inf
    m = re.match(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", s) or re.match(
        r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)", s
    )
    if not m:
        return None
    return float(m.group(0))


def tidy_number(num: Any) -> Any:
    """A float that is a whole number becomes an int (2 rather than 2.0)."""
    if isinstance(num, float) and math.isfinite(num) and num == math.floor(num) and abs(num) < 2**53:
        return int(num)
    return num


def present(value: Any) -> bool:
    """Ruby-style truthiness (only None, False and UNDEFINED are false), where the Ruby
    port this library follows depended on it."""
    return value is not None and value is not False and value is not UNDEFINED


def rstr(value: Any) -> str:
    """Text for building keys: None and UNDEFINED give "", booleans "true"/"false"."""
    if value is None or value is UNDEFINED:
        return ""
    return to_js_string(value)


def to_list(value: Any) -> list[Any]:
    """Ruby's Array(value) as the Ruby port used it: None -> [], list -> list, else [value]."""
    if value is None or value is UNDEFINED:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]
