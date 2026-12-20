"""One i18next instance: options, translations, the current language and t()."""

from __future__ import annotations

import copy
import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import _js as js
from . import _options as options_mod
from . import _utils as utils
from ._events import EventEmitter
from ._formatter import Formatter
from ._interpolator import Interpolator
from ._js import UNDEFINED
from ._language_utils import LanguageUtils
from ._logger import Logger
from ._plural_resolver import PluralResolver
from ._resource_store import ResourceStore
from ._translator import Translator

RTL_LANGUAGES = frozenset(
    [
        "ar",
        "shu",
        "sqr",
        "ssh",
        "xaa",
        "yhd",
        "yud",
        "aao",
        "abh",
        "abv",
        "acm",
        "acq",
        "acw",
        "acx",
        "acy",
        "adf",
        "ads",
        "aeb",
        "aec",
        "afb",
        "ajp",
        "apc",
        "apd",
        "arb",
        "arq",
        "ars",
        "ary",
        "arz",
        "auz",
        "avl",
        "ayh",
        "ayl",
        "ayn",
        "ayp",
        "bbz",
        "pga",
        "he",
        "iw",
        "ps",
        "pbt",
        "pbu",
        "pst",
        "prp",
        "prd",
        "ug",
        "ur",
        "ydd",
        "yds",
        "yih",
        "ji",
        "yi",
        "hbo",
        "men",
        "xmn",
        "fa",
        "jpr",
        "peo",
        "pes",
        "prs",
        "dv",
        "sam",
        "ckb",
    ]
)


def _defaults() -> dict[str, Any]:
    return {
        "debug": False,
        "ns": ["translation"],
        "defaultNS": ["translation"],
        "fallbackLng": False,
        "fallbackNS": False,
        "supportedLngs": False,
        "nonExplicitSupportedLngs": False,
        "load": "all",
        "preload": False,
        "keySeparator": ".",
        "nsSeparator": ":",
        "pluralSeparator": "_",
        "contextSeparator": "_",
        "partialBundledLanguages": False,
        "saveMissing": False,
        "updateMissing": False,
        "saveMissingTo": "fallback",
        "saveMissingPlurals": True,
        "missingKeyHandler": False,
        "missingInterpolationHandler": False,
        "postProcess": False,
        "postProcessPassResolved": False,
        "returnNull": False,
        "returnEmptyString": False,
        "returnObjects": False,
        "joinArrays": False,
        "returnedObjectHandler": False,
        "parseMissingKeyHandler": False,
        "appendNamespaceToMissingKey": False,
        "appendNamespaceToCIMode": False,
        "interpolation": {
            "escapeValue": True,
            "prefix": "{{",
            "suffix": "}}",
            "formatSeparator": ",",
            "unescapePrefix": "-",
            "nestingPrefix": "$t(",
            "nestingSuffix": ")",
            "nestingOptionsSeparator": ",",
            "maxReplaces": 1000,
            "skipOnVariables": True,
        },
    }


def read_directory(
    directory: str | os.PathLike[str], pattern: str = "{{lng}}/{{ns}}.json"
) -> dict[str, dict[str, Any]]:
    """Reads translation files laid out as <dir>/<lng>/<ns>.json into a resources dict.
    pattern can also be "{{lng}}.json" (one namespace, "translation") or "{{ns}}/{{lng}}.json"."""
    regexp = re.compile(
        "\\A"
        + re.escape(pattern)
        .replace(re.escape("{{lng}}"), "(?P<lng>[^/]+)")
        .replace(re.escape("{{ns}}"), "(?P<ns>[^/]+)")
        + "\\Z"
    )
    root = Path(directory)
    out: dict[str, dict[str, Any]] = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        m = regexp.match(rel)
        if not m:
            continue
        ns = m.group("ns") if "ns" in m.groupdict() else "translation"
        out.setdefault(m.group("lng"), {})[ns] = json.loads(path.read_text(encoding="utf-8"))
    return out


class I18next(EventEmitter):
    """An i18next instance.

        i18n = I18next(lng="de", fallback_lng="en", resources={...})
        i18n.t("welcome", name="Ada")

    Options may be written in snake_case (fallback_lng) or as in i18next (fallbackLng).
    """

    def __init__(self, options: dict[str, Any] | None = None, **kwargs: Any) -> None:
        super().__init__()
        self.options: dict[str, Any] = _defaults()
        self._user_options: dict[str, Any] = {}
        self._post_processors: dict[str, Callable[..., Any]] = {}
        self.services: dict[str, Any] = {"post_processors": self._post_processors}
        self._configured_lngs: list[str] = []
        self.language: Any = None
        self.languages: Any = None
        self.resolved_language: Any = None
        self.is_initialized = False
        if options or kwargs:
            self.init(options, **kwargs)

    def init(self, options: dict[str, Any] | None = None, **kwargs: Any) -> I18next:
        opts = options_mod.init({**(options or {}), **kwargs})
        if opts.get("resources"):
            opts["resources"] = utils.deep_stringify(opts["resources"])
        if opts.get("defaultNS") is None and js.present(opts.get("ns")):
            if isinstance(opts["ns"], str):
                opts["defaultNS"] = opts["ns"]
            elif "translation" not in opts["ns"]:
                opts["defaultNS"] = opts["ns"][0] if opts["ns"] else None
        self._transform_options(opts)
        self._user_options = {**self._user_options, **opts}
        merged = {**self.options, **opts}
        merged["interpolation"] = {
            **_defaults()["interpolation"],
            **(self.options.get("interpolation") or {}),
            **(opts.get("interpolation") or {}),
        }
        self.options = merged
        if "keySeparator" in self._user_options:
            self.options["userDefinedKeySeparator"] = self._user_options["keySeparator"]
        if "nsSeparator" in self._user_options:
            self.options["userDefinedNsSeparator"] = self._user_options["nsSeparator"]
        for code in self._configured_codes(self._user_options):
            if code not in self._configured_lngs:
                self._configured_lngs.append(code)

        self.logger = Logger(self.options.get("logger"), debug=js.truthy(self.options.get("debug")))
        lu = LanguageUtils(self.options, self.logger)
        self.store = ResourceStore(self.options.get("resources") or {}, self.options)
        self.formatter = Formatter(self.logger, self.options)
        self.services["logger"] = self.logger
        self.services["resource_store"] = self.store
        self.services["language_utils"] = lu
        self.services["plural_resolver"] = PluralResolver(
            lu, {"prepend": self.options.get("pluralSeparator")}, self.logger
        )
        self.services["formatter"] = self.formatter
        self.services["has_loaded_namespace"] = lambda ns: self.has_loaded_namespace(ns)
        interpolator = Interpolator(self.options, self.logger)
        interpolator.format_fn = self.formatter.format
        self.services["interpolator"] = interpolator
        self.translator = Translator(self.services, self.options)
        self.translator.on("*", lambda event, *args: self.emit(event, *args))
        self.store.on("*", lambda event, *args: self.emit(event, *args))

        if js.truthy(self.options.get("fallbackLng")) and not js.truthy(self.options.get("lng")):
            codes = lu.get_fallback_codes(self.options["fallbackLng"])
            if codes and codes[0] != "dev":
                self.options["lng"] = codes[0]
        if not js.truthy(self.options.get("lng")):
            self.logger.warn("init: no lng is defined")
        self.is_initialized = True
        self.change_language(self.options.get("lng"))
        self.emit("initialized", self.options)
        return self

    # -- translating -------------------------------------------------------------------

    def t(self, keys: Any, options: Any = None, *rest: Any, **kwargs: Any) -> Any:
        """Translates a key (or the first of a list of keys that exists).

        Options can be snake_case or camelCase; any other keyword is interpolation data.
        A string second argument is the default value."""
        opt = {**self._overload_options(options, rest), **kwargs}
        return self.translator.translate(keys, options_mod.translate(opt))

    translate = t

    def exists(self, key: Any, options: dict[str, Any] | None = None, **kwargs: Any) -> bool:
        opt = options_mod.translate({**(options or {}), **kwargs})
        opt.setdefault("interpolation", {})
        return self.translator.exists(key, opt)

    def change_language(self, lng: Any = None) -> I18next:
        lngs = lng
        supported = self.options.get("supportedLngs")
        if js.present(lngs) and not js.present(supported):
            lst = js.to_list(lngs)
            kept = [c for c in lst if not self._refused_code(c)]
            if len(kept) < len(lst):
                lngs = kept
        first = lngs if isinstance(lngs, str) else (lngs[0] if isinstance(lngs, list) and lngs else None)
        lu = self.services["language_utils"]
        if self.store.has_language_some_translations(first):
            l = first
        else:
            l = lu.get_best_match_from_codes([lngs] if isinstance(lngs, str) else lngs)
        if js.present(supported) and self._refused_code(l):
            l = lu.get_best_match_from_codes([])
        if js.truthy(l):
            self.language = l
            self.languages = lu.to_resolve_hierarchy(l)
            self.resolved_language = None
            self._set_resolved_language(l)
            self.translator.change_language(l)
            self.emit("languageChanged", l)
            self.logger.log("languageChanged", l)
        return self

    def get_fixed_t(self, lng: Any = None, ns: Any = None, key_prefix: Any = None) -> FixedT:
        """A translate function bound to a language, namespace and/or key prefix:
        ``t = i18n.get_fixed_t("de", "common", "buttons"); t("save")``."""
        return FixedT(self, lng, ns, key_prefix)

    fixed_t = get_fixed_t

    # -- resources ---------------------------------------------------------------------

    def add_resource(self, lng: str, ns: str, key: str, value: Any, options: dict[str, Any] | None = None) -> I18next:
        self.store.add_resource(
            str(lng), str(ns), str(key), utils.deep_stringify(value), {"silent": False, **options_mod.init(options)}
        )
        return self

    def add_resources(self, lng: str, ns: str, resources: dict[str, Any]) -> I18next:
        self.store.add_resources(str(lng), str(ns), resources)
        return self

    def add_resource_bundle(
        self, lng: str, ns: str, resources: Any, deep: bool = False, overwrite: bool = False
    ) -> I18next:
        self.store.add_resource_bundle(str(lng), str(ns), resources, deep, overwrite)
        return self

    def remove_resource_bundle(self, lng: str, ns: str) -> I18next:
        self.store.remove_resource_bundle(str(lng), str(ns))
        return self

    def get_resource(self, lng: str, ns: str, key: str, options: dict[str, Any] | None = None) -> Any:
        v = self.store.get_resource(str(lng), str(ns), str(key), options_mod.init(options))
        return None if v is UNDEFINED else v

    def has_resource_bundle(self, lng: str, ns: str) -> bool:
        return self.store.has_resource_bundle(str(lng), str(ns))

    def get_resource_bundle(self, lng: str, ns: str | None = None) -> Any:
        v = self.store.get_resource_bundle(str(lng), ns)
        return None if v is UNDEFINED else v

    def get_data_by_language(self, lng: str) -> Any:
        return self.store.get_data_by_language(str(lng))

    def load_directory(self, directory: str | os.PathLike[str], pattern: str = "{{lng}}/{{ns}}.json") -> I18next:
        """Adds bundles from files laid out as <dir>/<lng>/<ns>.json (the
        i18next-http-backend layout, e.g. public/locales)."""
        for lng, namespaces in read_directory(directory, pattern).items():
            for ns, data in namespaces.items():
                self.add_resource_bundle(lng, ns, data, True, True)
        return self

    def load_namespaces(self, *ns: Any) -> I18next:
        for n in ns:
            for item in js.to_list(n):
                if str(item) not in self.options["ns"]:
                    self.options["ns"].append(str(item))
        return self

    def set_default_namespace(self, ns: Any) -> I18next:
        self.options["defaultNS"] = ns
        self.translator.options["defaultNS"] = ns
        return self

    def has_loaded_namespace(self, ns: Any, options: dict[str, Any] | None = None) -> bool:
        return bool(self.is_initialized and self.languages)

    def dir(self, lng: Any = None) -> str:
        """ "rtl" or "ltr" for a language (the current one by default)."""
        if not lng:
            lng = self.resolved_language or (self.languages[0] if self.languages else self.language)
        if not js.truthy(lng):
            return "ltr"
        lu = self.services.get("language_utils") or LanguageUtils(_defaults(), Logger())
        down = lng.lower()
        if down.find("-latn") > 1:
            return "ltr"
        part = js.rstr(lu.get_language_part_from_code(lng)).lower()
        return "rtl" if part in RTL_LANGUAGES or down.find("-arab") > 1 else "ltr"

    # -- formats and post-processors ---------------------------------------------------

    def add_formatter(self, name: str, fn: Callable[[Any, Any, dict[str, Any]], Any]) -> I18next:
        """Registers a format for "{{value, name}}": fn(value, lng, options) -> formatted."""
        self.formatter.add(name, fn)
        return self

    def add_cached_formatter(
        self, name: str, factory: Callable[[Any, dict[str, Any]], Callable[[Any], Any]]
    ) -> I18next:
        """Registers a cached format: factory(lng, options) returns fn(value), cached per
        language and options."""
        self.formatter.add_cached(name, factory)
        return self

    def add_post_processor(self, name: str, fn: Callable[[Any, Any, dict[str, Any], Any], Any]) -> I18next:
        """Registers a post-processor used with post_process="name":
        fn(value, keys, options, translator) returns the new value (or None to keep it)."""
        self._post_processors[str(name)] = fn
        return self

    def use(self, module: Any) -> I18next:
        """Registers an object with ``name`` and ``process(value, keys, options, translator)``."""
        if not hasattr(module, "name") or not hasattr(module, "process"):
            raise TypeError("use: pass an object with name and process")
        return self.add_post_processor(module.name, module.process)

    def clone_instance(self, options: dict[str, Any] | None = None, **kwargs: Any) -> I18next:
        """A new instance with these options and the same translations
        (fork_resource_store=True copies them)."""
        opts = options_mod.init({**(options or {}), **kwargs})
        fork = opts.pop("forkResourceStore", None) or opts.pop("fork_resource_store", None)
        data = copy.deepcopy(self.store.data) if fork else self.store.data
        clone = I18next()
        base = {k: v for k, v in self._user_options.items() if k != "resources"}
        clone.init({**base, **opts, "resources": {}})
        clone.store.data = data
        clone._post_processors.update(self._post_processors)
        clone.formatter.formats.update(self.formatter.formats)
        clone.change_language(opts.get("lng") or self.language)
        return clone

    def to_dict(self) -> dict[str, Any]:
        return {
            "options": self.options,
            "store": self.store.data,
            "language": self.language,
            "languages": self.languages,
            "resolvedLanguage": self.resolved_language,
        }

    # -- internals ---------------------------------------------------------------------

    @staticmethod
    def _transform_options(opts: dict[str, Any]) -> None:
        for k in ("ns", "fallbackLng", "fallbackNS"):
            if isinstance(opts.get(k), str):
                opts[k] = [opts[k]]
        if isinstance(opts.get("supportedLngs"), list) and "cimode" not in opts["supportedLngs"]:
            opts["supportedLngs"] = [*opts["supportedLngs"], "cimode"]

    @staticmethod
    def _configured_codes(opts: dict[str, Any]) -> list[str]:
        codes: list[Any] = js.to_list(opts.get("supportedLngs") or []) + js.to_list(opts.get("preload") or [])
        codes += list((opts.get("resources") or {}).keys())
        fb = opts.get("fallbackLng")
        if isinstance(fb, (str, list)):
            codes += js.to_list(fb)
        elif isinstance(fb, dict):
            for code, lst in fb.items():
                if str(code) != "default":
                    codes.append(str(code))
                codes += js.to_list(lst)
        return [str(c) for c in codes]

    def _refused_code(self, code: Any) -> bool:
        if not isinstance(code, str) or utils.is_safe_language_code(code) or code in self._configured_lngs:
            return False
        self.logger.once(f"lng:{code}", "warn", f"refused the language code '{code[:64]}'")
        return True

    def _set_resolved_language(self, lng: Any) -> None:
        if not js.truthy(lng) or self.languages is None or lng in ("cimode", "dev"):
            return
        for l in self.languages:
            if l in ("cimode", "dev"):
                continue
            if self.store.has_language_some_translations(l):
                self.resolved_language = l
                break
        if not self.resolved_language and lng not in self.languages and self.store.has_language_some_translations(lng):
            self.resolved_language = lng
            self.languages.insert(0, lng)

    @staticmethod
    def _overload_options(options: Any, rest: tuple[Any, ...]) -> dict[str, Any]:
        if isinstance(options, dict):
            return dict(options)
        if options is None:
            return dict(next((r for r in rest if isinstance(r, dict)), {}))
        ret: dict[str, Any] = {"defaultValue": js.rstr(options)}
        if rest and isinstance(rest[0], str):
            ret["tDescription"] = rest[0]
        extra = next((r for r in rest if isinstance(r, dict)), None)
        return {**ret, **extra} if extra else ret


class FixedT:
    """What I18next.get_fixed_t returns: call it like t."""

    def __init__(self, instance: I18next, lng: Any, ns: Any, key_prefix: Any) -> None:
        self._instance = instance
        self.lng: Any = None
        self.lngs: Any = None
        if isinstance(lng, str):
            self.lng = lng
        else:
            self.lngs = lng
        self.ns = ns
        self.key_prefix = key_prefix

    def __call__(self, key: Any, options: Any = None, *rest: Any, **kwargs: Any) -> Any:
        opt = options_mod.translate({**I18next._overload_options(options, rest), **kwargs})
        # Like i18next, these keys are always set (None when there is no value).
        if not js.truthy(opt.get("lng")):
            opt["lng"] = self.lng
        if not js.truthy(opt.get("lngs")):
            opt["lngs"] = self.lngs
        if not js.truthy(opt.get("ns")):
            opt["ns"] = self.ns
        if opt.get("keyPrefix") != "":
            opt["keyPrefix"] = next(
                (v for v in (opt.get("keyPrefix"), self.key_prefix) if js.truthy(v)), self.key_prefix
            )
        prefix = opt.get("keyPrefix")
        sep = self._instance.options["keySeparator"] if js.truthy(self._instance.options.get("keySeparator")) else "."
        if js.truthy(prefix) and isinstance(key, list):
            result_key: Any = [f"{prefix}{sep}{k}" for k in key]
        else:
            result_key = f"{prefix}{sep}{key}" if js.truthy(prefix) else key
        return self._instance.t(result_key, opt)

    t = __call__
