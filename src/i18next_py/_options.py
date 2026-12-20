"""Turns Python-style options (snake_case) into the camelCase keys i18next uses."""

from __future__ import annotations

import re
from typing import Any

INIT_KEYS = [
    "lng",
    "fallbackLng",
    "fallbackNS",
    "defaultNS",
    "ns",
    "supportedLngs",
    "nonExplicitSupportedLngs",
    "load",
    "preload",
    "lowerCaseLng",
    "cleanCode",
    "keySeparator",
    "nsSeparator",
    "pluralSeparator",
    "contextSeparator",
    "saveMissing",
    "updateMissing",
    "saveMissingTo",
    "saveMissingPlurals",
    "missingKeyHandler",
    "missingInterpolationHandler",
    "postProcess",
    "postProcessPassResolved",
    "returnNull",
    "returnEmptyString",
    "returnObjects",
    "returnDetails",
    "joinArrays",
    "returnedObjectHandler",
    "parseMissingKeyHandler",
    "appendNamespaceToMissingKey",
    "appendNamespaceToCIMode",
    "ignoreJSONStructure",
    "missingKeyNoValueFallbackToKey",
    "interpolation",
    "resources",
    "debug",
    "logger",
    "partialBundledLanguages",
]

T_KEYS = [
    "defaultValue",
    "count",
    "context",
    "replace",
    "lng",
    "lngs",
    "fallbackLng",
    "ns",
    "keySeparator",
    "nsSeparator",
    "returnObjects",
    "returnDetails",
    "joinArrays",
    "postProcess",
    "interpolation",
    "skipInterpolation",
    "ordinal",
    "keyPrefix",
    "nest",
    "missingInterpolationHandler",
    "applyPostProcessor",
    "appendNamespaceToCIMode",
    "missingKeyNoValueFallbackToKey",
    "ignoreJSONStructure",
    "formatParams",
    "tDescription",
]

INTERPOLATION_KEYS = [
    "escape",
    "escapeValue",
    "useRawValueToEscape",
    "prefix",
    "suffix",
    "formatSeparator",
    "unescapePrefix",
    "unescapeSuffix",
    "nestingPrefix",
    "nestingSuffix",
    "nestingOptionsSeparator",
    "maxReplaces",
    "skipOnVariables",
    "alwaysFormat",
    "defaultVariables",
]


def underscore(name: str) -> str:
    name = name.replace("JSON", "Json").replace("CIMode", "Cimode").replace("NS", "Ns")
    return re.sub(r"([A-Z])", lambda m: "_" + m.group(1).lower(), name)


def _table(keys: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for k in keys:
        out[k] = k
        out[underscore(k)] = k
    return out


INIT_TABLE = _table(INIT_KEYS)
T_TABLE = _table(T_KEYS)
INTERPOLATION_TABLE = _table(INTERPOLATION_KEYS)


def init(options: dict[str, Any] | None) -> dict[str, Any]:
    """Init options: every known key may be written in snake_case."""
    out: dict[str, Any] = {}
    for k, v in (options or {}).items():
        key = INIT_TABLE.get(str(k), str(k))
        out[key] = interpolation(v) if key == "interpolation" else v
    return out


def interpolation(options: Any) -> Any:
    if not isinstance(options, dict):
        return options
    return {INTERPOLATION_TABLE.get(str(k), str(k)): v for k, v in options.items()}


def translate(options: dict[str, Any] | None) -> dict[str, Any]:
    """t() options: known option names may be snake_case; everything else is
    interpolation data and keeps its name. default_value_one -> defaultValue_one."""
    out: dict[str, Any] = {}
    for k, v in (options or {}).items():
        key = str(k)
        if key in T_TABLE:
            key = T_TABLE[key]
        elif key.startswith("default_value"):
            key = "defaultValue" + key[len("default_value") :]
        out[key] = interpolation(v) if key == "interpolation" else v
    return out
