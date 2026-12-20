"""The heart of i18next: key lookup with namespaces, fallbacks, plurals, context, objects,
interpolation and nesting."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

from . import _js as js
from . import _utils as utils
from ._events import EventEmitter
from ._js import UNDEFINED


@dataclass
class Details:
    """What t() returns with return_details=True."""

    res: Any
    used_key: Any = None
    exact_used_key: Any = None
    used_lng: Any = None
    used_ns: Any = None
    used_params: dict[str, Any] = field(default_factory=dict)
    _is_details: bool = field(default=True, repr=False)


class NestingError(RecursionError):
    """$t() nesting that goes around in a loop (i18next itself overflows the stack)."""


MAX_NESTING_DEPTH = 100

NOT_OBJECT_KEYS = [
    "defaultValue", "ordinal", "context", "replace", "lng", "lngs", "fallbackLng", "ns", "keySeparator",
    "nsSeparator", "returnObjects", "returnDetails", "joinArrays", "postProcess", "interpolation",
]  # fmt: skip

_nesting = threading.local()


def _first_truthy(*values: Any) -> Any:
    return next((v for v in values if js.truthy(v)), None)


def _is_zero(count: Any) -> bool:
    return js.is_number(count) and count == 0


def _handle_as_object(res: Any) -> bool:
    """i18next's shouldHandleAsObject: anything but a string, boolean or number (None too)."""
    return not isinstance(res, (str, bool)) and not js.is_number(res)


def has_default_value(options: dict[str, Any]) -> bool:
    return any(str(k).startswith("defaultValue") and v is not UNDEFINED for k, v in options.items())


class Translator(EventEmitter):
    def __init__(self, services: dict[str, Any], options: dict[str, Any]) -> None:
        super().__init__()
        self.services = services
        self.options = options
        self.options.setdefault("keySeparator", ".")
        self.logger = services["logger"].create("translator")
        self.language: Any = None

    @property
    def _store(self) -> Any:
        return self.services["resource_store"]

    @property
    def _lu(self) -> Any:
        return self.services["language_utils"]

    @property
    def _plurals(self) -> Any:
        return self.services["plural_resolver"]

    @property
    def _interpolator(self) -> Any:
        return self.services["interpolator"]

    def change_language(self, lng: Any) -> None:
        if js.truthy(lng):
            self.language = lng

    def exists(self, key: Any, opt: dict[str, Any] | None = None) -> bool:
        opt = opt or {}
        if key is None:
            return False
        resolved = self.resolve(key, opt)
        if resolved["res"] is UNDEFINED:
            return False
        return not (opt.get("returnObjects") is False and _handle_as_object(resolved["res"]))

    def extract_from_key(self, key: str, opt: dict[str, Any]) -> tuple[str, list[Any]]:
        ns_separator = opt["nsSeparator"] if "nsSeparator" in opt else self.options.get("nsSeparator")
        if ns_separator is None:
            ns_separator = ":"
        key_separator = opt["keySeparator"] if "keySeparator" in opt else self.options.get("keySeparator")
        namespaces: Any = _first_truthy(opt.get("ns"), self.options.get("defaultNS")) or []
        would_check = js.truthy(ns_separator) and ns_separator in key
        seems_natural = (
            would_check
            and not js.truthy(self.options.get("userDefinedKeySeparator"))
            and not js.truthy(opt.get("keySeparator"))
            and not js.truthy(self.options.get("userDefinedNsSeparator"))
            and not js.truthy(opt.get("nsSeparator"))
            and not utils.looks_like_object_path(key, ns_separator, key_separator)
        )
        if would_check and not seems_natural:
            if self._interpolator.nesting_regexp.search(key):
                return key, js.to_list(namespaces)
            parts = key.split(ns_separator)
            if ns_separator != key_separator or parts[0] in self.options["ns"]:
                namespaces = parts.pop(0)
            key = (ns_separator if key_separator is False else js.rstr(key_separator)).join(parts)
        return key, [namespaces] if isinstance(namespaces, str) else js.to_list(namespaces)

    def translate(self, keys: Any, opt: dict[str, Any] | None = None, last_key: Any = None) -> Any:
        opt = dict(opt or {})
        if keys is None:
            return ""
        if not isinstance(keys, list):
            keys = [js.rstr(keys)]
        keys = [js.rstr(k) for k in keys]
        return_details = opt["returnDetails"] if "returnDetails" in opt else self.options.get("returnDetails")
        key_separator = opt["keySeparator"] if "keySeparator" in opt else self.options.get("keySeparator")
        key, namespaces = self.extract_from_key(keys[-1], opt)
        namespace = namespaces[-1] if namespaces else None
        ns_separator = opt["nsSeparator"] if "nsSeparator" in opt else self.options.get("nsSeparator")
        if ns_separator is None:
            ns_separator = ":"
        lng = opt["lng"] if js.truthy(opt.get("lng")) else self.language
        append_ns_cimode = js.truthy(opt.get("appendNamespaceToCIMode")) or js.truthy(
            self.options.get("appendNamespaceToCIMode")
        )
        if isinstance(lng, str) and lng.lower() == "cimode":
            res = f"{js.rstr(namespace)}{js.rstr(ns_separator)}{key}" if append_ns_cimode else key
            if return_details:
                return Details(res, key, key, lng, namespace, self.used_params(opt))
            return res

        resolved = self.resolve(keys, opt)
        res = resolved["res"]
        res_used_key = resolved["used_key"] if js.truthy(resolved["used_key"]) else key
        res_exact_used_key = resolved["exact_used_key"] if js.truthy(resolved["exact_used_key"]) else key
        join_arrays = opt["joinArrays"] if "joinArrays" in opt else self.options.get("joinArrays")
        needs_plural = "count" in opt and not isinstance(opt["count"], str)
        has_default = has_default_value(opt)
        sep = js.rstr(self.options.get("pluralSeparator"))
        ordinal = js.truthy(opt.get("ordinal"))
        default_suffix = self._plurals.get_suffix(lng, opt["count"], opt) if needs_plural else ""
        ordinal_fallback_suffix = (
            self._plurals.get_suffix(lng, opt["count"], {"ordinal": False}) if ordinal and needs_plural else ""
        )
        needs_zero = needs_plural and not ordinal and _is_zero(opt["count"])
        other_default = opt["defaultValue"] if opt.get("defaultValue") is not None else None
        if other_default is UNDEFINED:
            other_default = None
        if other_default is None and needs_plural:
            other_default = opt.get(f"defaultValue{f'{sep}ordinal{sep}' if ordinal else sep}other")
        count_default = opt.get(f"defaultValue{default_suffix}")
        if count_default is None:
            count_default = opt.get(f"defaultValue{ordinal_fallback_suffix}")
        if count_default is None:
            count_default = other_default
        default_value = opt.get(f"defaultValue{sep}zero") if needs_zero else None
        if default_value is None:
            default_value = count_default

        res_for_obj = res
        if not js.truthy(res) and has_default:
            res_for_obj = default_value
        object_hit = (
            js.truthy(res_for_obj)
            and js.is_object(res_for_obj)
            and not (isinstance(join_arrays, str) and isinstance(res_for_obj, list))
        )
        object_not_returned = (
            object_hit and not js.truthy(opt.get("returnObjects")) and not js.truthy(self.options.get("returnObjects"))
        )
        handler = self.options.get("returnedObjectHandler")
        if object_not_returned and callable(handler):
            r = handler(res_used_key, res_for_obj, {**opt, "ns": namespaces})
            return self._details_from(resolved, r, opt) if return_details else r
        if object_not_returned:
            self.logger.warn("accessing an object - but returnObjects options is not enabled!")

        if object_hit and not object_not_returned:
            if js.truthy(key_separator):
                is_array = isinstance(res_for_obj, list)
                copy: Any = [] if is_array else {}
                new_key = res_exact_used_key if is_array else res_used_key
                for m in js.keys(res_for_obj):
                    deep_key = f"{new_key}{key_separator}{m}"
                    sub_opt = {**opt, "joinArrays": False, "ns": namespaces}
                    if has_default and not js.truthy(res):
                        dv = js.get(default_value, m) if _handle_as_object(default_value) else UNDEFINED
                        if dv is UNDEFINED:
                            sub_opt.pop("defaultValue", None)
                        else:
                            sub_opt["defaultValue"] = dv
                    value = self.translate(deep_key, sub_opt)
                    if js.strict_equal(value, deep_key):
                        value = js.get(res_for_obj, m)
                    js.set_value(copy, m, value)
                res = copy
        elif isinstance(join_arrays, str) and isinstance(res, list):
            res = join_arrays.join("" if js.is_nullish(v) else js.to_js_string(v) for v in res)
            if res != "":
                res = self._extend_translation(res, keys, opt, resolved, last_key)
        else:
            used_default = False
            used_key = False
            if object_not_returned:
                res = UNDEFINED
            if (
                not self.is_valid_lookup(res)
                and has_default
                and not (object_not_returned and _handle_as_object(default_value))
            ):
                used_default = True
                res = UNDEFINED if default_value is None else default_value
            if not self.is_valid_lookup(res) and not (used_default and js.strict_equal(res, "")):
                used_key = True
                res = key
            no_value_fallback = js.truthy(opt.get("missingKeyNoValueFallbackToKey")) or js.truthy(
                self.options.get("missingKeyNoValueFallbackToKey")
            )
            res_for_missing = UNDEFINED if no_value_fallback and used_key else res
            update_missing = (
                has_default and not js.strict_equal(default_value, res) and js.truthy(self.options.get("updateMissing"))
            )
            if not object_not_returned and (used_key or used_default or update_missing):
                missing_suffix = (
                    self._plurals.get_suffix(lng, opt["count"], opt) if needs_plural and not update_missing else ""
                )
                self.logger.log(
                    "updateKey" if update_missing else "missingKey",
                    lng,
                    namespace,
                    f"{key}{missing_suffix}",
                    default_value if update_missing else res,
                )
                self._handle_missing(
                    opt, lng, namespace, key, res, res_for_missing, default_value, count_default, other_default,
                    default_suffix, needs_plural, needs_zero, has_default, update_missing,
                )  # fmt: skip
            res = self._extend_translation(res, keys, opt, resolved, last_key)
            if used_key and js.strict_equal(res, key) and js.truthy(self.options.get("appendNamespaceToMissingKey")):
                res = f"{js.rstr(namespace)}{js.rstr(ns_separator)}{key}"
            parse_missing = self.options.get("parseMissingKeyHandler")
            if (used_key or used_default) and callable(parse_missing):
                shown_key = (
                    f"{js.rstr(namespace)}{js.rstr(ns_separator)}{key}"
                    if js.truthy(self.options.get("appendNamespaceToMissingKey"))
                    else key
                )
                res = parse_missing(shown_key, res if used_default else None, opt)
        if return_details:
            return self._details_from(resolved, res, opt)
        return res

    def _extend_translation(
        self, res: Any, keys: list[str], opt: dict[str, Any], resolved: dict[str, Any], last_key: Any
    ) -> Any:
        if not js.truthy(opt.get("skipInterpolation")):
            ip = self._interpolator
            if isinstance(opt.get("interpolation"), dict):
                merged = {
                    **self.options,
                    "interpolation": {
                        **(self.options.get("interpolation") or {}),
                        **{str(k): v for k, v in opt["interpolation"].items()},
                    },
                }
                ip = ip.with_options(merged)
            per_call_skip = (
                js.get(opt["interpolation"], "skipOnVariables")
                if isinstance(opt.get("interpolation"), dict)
                else UNDEFINED
            )
            if not isinstance(res, str):
                skip_on_variables: Any = False
            elif per_call_skip is UNDEFINED:
                skip_on_variables = js.truthy(js.get(self.options.get("interpolation") or {}, "skipOnVariables"))
            else:
                skip_on_variables = per_call_skip
            nest_before = 0
            if skip_on_variables and ip.nesting_prefix_text in res:
                nest_before = len(ip.nesting_regexp.findall(res))
            replace = opt.get("replace")
            data: Any = replace if js.truthy(replace) and not isinstance(replace, str) else opt
            defaults = js.get(self.options.get("interpolation") or {}, "defaultVariables")
            if isinstance(defaults, dict):
                data = {
                    **{str(k): v for k, v in defaults.items()},
                    **({str(k): v for k, v in data.items()} if isinstance(data, dict) else {}),
                }
            lng = _first_truthy(opt.get("lng"), self.language, resolved.get("used_lng") if resolved else None)
            res = ip.interpolate(res, data, lng, opt)
            if skip_on_variables and isinstance(res, str):
                nest_after = len(ip.nesting_regexp.findall(res)) if ip.nesting_prefix_text in res else 0
                if nest_before < nest_after:
                    opt["nest"] = False
            if not js.truthy(opt.get("lng")) and resolved and js.truthy(resolved.get("res")):
                opt["lng"] = _first_truthy(self.language, resolved.get("used_lng"))
            if opt.get("nest") is not False:

                def fc(k: str, o: dict[str, Any]) -> Any:
                    if last_key and last_key[0] == k and not js.truthy(opt.get("context")):
                        self.logger.warn(f"It seems you are nesting recursively key: {k} in key: {keys[0]}")
                        return None
                    return self._nested_translate(k, o, keys)

                res = ip.nest(res, fc, opt)
        return self._post_process(res, keys, opt, resolved)

    def resolve(self, keys: Any, opt: dict[str, Any] | None = None) -> dict[str, Any]:
        opt = opt or {}
        found: Any = UNDEFINED
        used_key = exact_used_key = used_lng = used_ns = None
        if isinstance(keys, str):
            keys = [keys]
        sep = js.rstr(self.options.get("pluralSeparator"))
        context_sep = self.options["contextSeparator"] if js.truthy(self.options.get("contextSeparator")) else "_"
        ordinal = js.truthy(opt.get("ordinal"))
        for k in keys:
            if self.is_valid_lookup(found):
                break
            key, namespaces = self.extract_from_key(js.rstr(k), opt)
            used_key = key
            if js.truthy(self.options.get("fallbackNS")):
                namespaces = namespaces + js.to_list(self.options["fallbackNS"])
            needs_plural = "count" in opt and not isinstance(opt["count"], str)
            needs_zero = needs_plural and not ordinal and _is_zero(opt["count"])
            context = opt.get("context")
            needs_context = (
                "context" in opt
                and (isinstance(context, str) or js.is_number(context))
                and not js.strict_equal(context, "")
            )
            context_text = js.make_string(context)
            if js.truthy(opt.get("lngs")):
                codes = opt["lngs"]
            else:
                codes = self._lu.to_resolve_hierarchy(
                    opt["lng"] if js.truthy(opt.get("lng")) else self.language,
                    opt.get("fallbackLng", UNDEFINED),
                )
            for ns in namespaces:
                if self.is_valid_lookup(found):
                    break
                used_ns = ns
                for code in codes:
                    if self.is_valid_lookup(found):
                        break
                    used_lng = code
                    final_keys = [key]
                    plural_suffix = self._plurals.get_suffix(code, opt["count"], opt) if needs_plural else ""
                    zero_suffix = f"{sep}zero"
                    ordinal_prefix = f"{sep}ordinal{sep}"
                    if needs_plural:
                        if ordinal and plural_suffix.startswith(ordinal_prefix):
                            final_keys.append(key + plural_suffix.replace(ordinal_prefix, sep, 1))
                        final_keys.append(key + plural_suffix)
                        if needs_zero:
                            final_keys.append(key + zero_suffix)
                    if needs_context:
                        context_key = f"{key}{context_sep}{context_text}"
                        final_keys.append(context_key)
                        if needs_plural:
                            if ordinal and plural_suffix.startswith(ordinal_prefix):
                                final_keys.append(context_key + plural_suffix.replace(ordinal_prefix, sep, 1))
                            final_keys.append(context_key + plural_suffix)
                            if needs_zero:
                                final_keys.append(context_key + zero_suffix)
                    if needs_plural:
                        other_suffix = f"{ordinal_prefix if ordinal else sep}other"
                        if plural_suffix != other_suffix:
                            if needs_context:
                                final_keys.insert(0, f"{key}{context_sep}{context_text}{other_suffix}")
                            final_keys.insert(0, key + other_suffix)
                    while final_keys:
                        possible = final_keys.pop()
                        if possible == "":
                            break
                        if self.is_valid_lookup(found):
                            continue
                        exact_used_key = possible
                        found = self.get_resource(code, ns, possible, opt)
        return {
            "res": found,
            "used_key": used_key,
            "exact_used_key": exact_used_key,
            "used_lng": used_lng,
            "used_ns": used_ns,
        }

    def is_valid_lookup(self, res: Any) -> bool:
        return (
            res is not UNDEFINED
            and not (not js.truthy(self.options.get("returnNull")) and res is None)
            and not (not js.truthy(self.options.get("returnEmptyString")) and js.strict_equal(res, ""))
        )

    def get_resource(self, code: Any, ns: Any, key: Any, options: dict[str, Any] | None = None) -> Any:
        return self._store.get_resource(code, ns, key, options or {})

    def used_params(self, options: dict[str, Any]) -> dict[str, Any]:
        replace = options.get("replace")
        use_replace = js.truthy(replace) and not isinstance(replace, str)
        # Like i18next, this is the replace object itself when nothing is added to it.
        data: dict[str, Any] = replace if use_replace and isinstance(replace, dict) else dict(options)
        if use_replace and not isinstance(replace, dict):
            data = {}
        if use_replace and "count" in options:
            data = {**data, "count": options["count"]}
        defaults = js.get(self.options.get("interpolation") or {}, "defaultVariables")
        if isinstance(defaults, dict):
            data = {**{str(k): v for k, v in defaults.items()}, **data}
        if not use_replace:
            data = {k: v for k, v in data.items() if k not in NOT_OBJECT_KEYS}
        return data

    def _nested_translate(self, key: str, options: dict[str, Any], keys: list[str]) -> Any:
        depth = getattr(_nesting, "depth", 0) + 1
        if depth > MAX_NESTING_DEPTH:
            raise NestingError(f"nesting is more than {MAX_NESTING_DEPTH} levels deep at key {key}")
        _nesting.depth = depth
        try:
            return self.translate(key, options, keys)
        finally:
            _nesting.depth = depth - 1

    def _details_from(self, resolved: dict[str, Any], res: Any, opt: dict[str, Any]) -> Details:
        return Details(
            res,
            resolved["used_key"],
            resolved["exact_used_key"],
            resolved["used_lng"],
            resolved["used_ns"],
            self.used_params(opt),
        )

    def _post_process(self, res: Any, keys: list[str], opt: dict[str, Any], resolved: dict[str, Any]) -> Any:
        names = (
            opt["postProcess"]
            if "postProcess" in opt and js.truthy(opt["postProcess"])
            else self.options.get("postProcess")
        )
        if isinstance(names, str):
            names = [names]
        if js.is_nullish(res) or not isinstance(names, list) or not names or opt.get("applyPostProcessor") is False:
            return res
        pp_options = opt
        if js.truthy(self.options.get("postProcessPassResolved")):
            pp_options = {"i18nResolved": {**resolved, "used_params": self.used_params(opt)}, **opt}
        for name in names:
            processor = self.services["post_processors"].get(str(name))
            if processor is None:
                self.logger.once(
                    f"postProcess:{name}", "warn", f"postProcess: '{name}' is not registered on this i18next instance"
                )
                continue
            out = processor(res, keys, pp_options, self)
            if out is not None:
                res = out
        return res

    def _handle_missing(
        self, opt: dict[str, Any], lng: Any, namespace: Any, key: str, res: Any, res_for_missing: Any,
        default_value: Any, count_default: Any, other_default: Any, default_suffix: str,
        needs_plural: bool, needs_zero: bool, has_default: bool, update_missing: bool,
    ) -> None:  # fmt: skip
        if not js.truthy(self.options.get("saveMissing")):
            return
        sep = js.rstr(self.options.get("pluralSeparator"))
        lngs: Any = []
        current = opt["lng"] if js.truthy(opt.get("lng")) else self.language
        fallback_lngs = self._lu.get_fallback_codes(self.options.get("fallbackLng"), current)
        save_to = self.options.get("saveMissingTo")
        if save_to == "fallback" and fallback_lngs and js.truthy(fallback_lngs[0]):
            lngs = list(fallback_lngs)
        elif save_to == "all":
            lngs = self._lu.to_resolve_hierarchy(current)
        else:
            lngs.append(current)

        def deliver(l: Any, k: str, specific_default: Any) -> None:
            if has_default and not js.strict_equal(specific_default, res):
                default_for_missing = specific_default
            else:
                default_for_missing = res_for_missing
            if default_for_missing is UNDEFINED:
                default_for_missing = None
            handler = self.options.get("missingKeyHandler")
            if callable(handler):
                handler(l, namespace, k, default_for_missing, update_missing, opt)
            elif (
                isinstance(l, list)
                and l
                and js.truthy(l[0])
                and k != ""
                and self.services.get("has_loaded_namespace")
                and self.services["has_loaded_namespace"](namespace)
            ):
                self._store.add_resource(js.rstr(l[0]), js.rstr(namespace), k, default_for_missing)
            self.emit("missingKey", l, namespace, k, res)

        if js.truthy(self.options.get("saveMissingPlurals")) and needs_plural:
            for language in lngs:
                suffixes = self._plurals.get_suffixes(language, opt)
                zero_default = opt.get(f"defaultValue{sep}zero")
                if needs_zero and zero_default is not None and f"{sep}zero" not in suffixes:
                    suffixes.append(f"{sep}zero")
                for suffix in suffixes:
                    value = opt.get(f"defaultValue{suffix}")
                    if value is None:
                        value = count_default if suffix == default_suffix else other_default
                    if value is None:
                        value = default_value
                    deliver([language], key + suffix, value)
        else:
            deliver(lngs, key, default_value)
