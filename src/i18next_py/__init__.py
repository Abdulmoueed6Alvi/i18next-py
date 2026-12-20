"""A Python port of i18next (https://www.i18next.com).

Your Python backend reads the same i18next JSON translation files as your React, Vue or
Svelte frontend and gets the same answers: keys, namespaces, CLDR plurals, context,
interpolation, ``$t()`` nesting and fallback languages.

    from i18next_py import I18next

    i18n = I18next(lng="en", fallback_lng="en")
    i18n.load_directory("public/locales")
    i18n.t("cart.items", count=3)
"""

from __future__ import annotations

from typing import Any

from ._instance import FixedT, I18next, read_directory
from ._js import UNDEFINED
from ._translator import Details, NestingError
from .locale import InvalidLocaleError, canonicalize
from .plural_rules import PluralRules

__version__ = "0.1.0"

#: The i18next version whose behaviour this library follows.
I18NEXT_VERSION = "27.2.15"

__all__ = [
    "I18NEXT_VERSION",
    "UNDEFINED",
    "Details",
    "FixedT",
    "I18next",
    "InvalidLocaleError",
    "NestingError",
    "PluralRules",
    "__version__",
    "canonicalize",
    "create_instance",
    "read_directory",
]


def create_instance(options: dict[str, Any] | None = None, **kwargs: Any) -> I18next:
    """``i18next.createInstance(options)``: the same as ``I18next(options)``."""
    return I18next(options, **kwargs)
