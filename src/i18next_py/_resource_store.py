"""Holds the translations: data[lng][ns] = nested dict of strings."""

from __future__ import annotations

from typing import Any

from . import _js as js
from . import _utils as utils
from ._events import EventEmitter
from ._js import UNDEFINED


class ResourceStore(EventEmitter):
    def __init__(self, data: dict[str, Any] | None, options: dict[str, Any]) -> None:
        super().__init__()
        self.data: dict[str, Any] = data if data is not None else {}
        self.options = options
        self.options.setdefault("keySeparator", ".")
        self.options.setdefault("ignoreJSONStructure", True)

    def add_namespaces(self, ns: str) -> None:
        if ns not in self.options["ns"]:
            self.options["ns"].append(ns)

    def remove_namespaces(self, ns: str) -> None:
        if ns in self.options["ns"]:
            self.options["ns"].remove(ns)

    def get_resource(self, lng: Any, ns: Any, key: Any = None, options: dict[str, Any] | None = None) -> Any:
        options = options or {}
        key_separator = options["keySeparator"] if "keySeparator" in options else self.options["keySeparator"]
        ignore_json = (
            options["ignoreJSONStructure"] if "ignoreJSONStructure" in options else self.options["ignoreJSONStructure"]
        )
        path = [str(lng), str(ns)]
        if js.truthy(key):
            if isinstance(key, list):
                path += [str(k) for k in key]
            elif isinstance(key, str) and js.truthy(key_separator):
                path += key.split(key_separator)
            else:
                path.append(str(key))
        result = utils.get_path(self.data, path)
        if not js.is_nullish(result) or not ignore_json or not isinstance(key, str):
            return result
        bundle = js.get(js.get(self.data, str(lng)), str(ns))
        return utils.deep_find(None if bundle is UNDEFINED else bundle, key, key_separator)

    def add_resource(self, lng: str, ns: str, key: str, value: Any, options: dict[str, Any] | None = None) -> None:
        options = {"silent": False} if options is None else options
        self._assert_separate("addResource", lng, ns, key)
        key_separator = options["keySeparator"] if "keySeparator" in options else self.options["keySeparator"]
        path = [lng, ns]
        if js.truthy(key):
            path += key.split(key_separator) if js.truthy(key_separator) else [key]
        self.add_namespaces(ns)
        utils.set_path(self.data, path, value)
        if not options.get("silent"):
            self.emit("added", lng, ns, key, value)

    def add_resources(self, lng: str, ns: str, resources: Any, options: dict[str, Any] | None = None) -> None:
        options = {"silent": False} if options is None else options
        self._assert_separate("addResources", lng, ns)
        for k, v in (resources or {}).items():
            if str(k) in ("__proto__", "constructor"):
                continue
            self.add_resource(lng, ns, str(k), utils.deep_stringify(v), {"silent": True})
        if not options.get("silent"):
            self.emit("added", lng, ns, resources)

    def add_resource_bundle(
        self,
        lng: str,
        ns: str,
        resources: Any,
        deep: bool = False,
        overwrite: bool = False,
        options: dict[str, Any] | None = None,
    ) -> None:
        options = options or {}
        self._assert_separate("addResourceBundle", lng, ns)
        path = [lng, ns]
        self.add_namespaces(ns)
        pack = utils.get_path(self.data, path)
        if not js.truthy(pack):
            pack = {}
        resources = utils.deep_stringify(resources or {})
        if deep:
            utils.deep_extend(pack, resources, overwrite)
        else:
            pack = {**pack, **resources}
        utils.set_path(self.data, path, pack)
        if not options.get("silent"):
            self.emit("added", lng, ns, resources)

    def remove_resource_bundle(self, lng: str, ns: str) -> None:
        if self.has_resource_bundle(lng, ns) and isinstance(self.data.get(lng), dict):
            self.data[lng].pop(ns, None)
        self.remove_namespaces(ns)
        self.emit("removed", lng, ns)

    def has_resource_bundle(self, lng: str, ns: str) -> bool:
        return self.get_resource(lng, ns) is not UNDEFINED

    def get_resource_bundle(self, lng: str, ns: Any = None) -> Any:
        ns = ns or self.options["defaultNS"]
        if isinstance(ns, list):
            ns = ns[0]
        return self.get_resource(lng, ns)

    def get_data_by_language(self, lng: Any) -> Any:
        v = js.get(self.data, str(lng))
        return None if v is UNDEFINED else v

    def has_language_some_translations(self, lng: Any) -> bool:
        data = self.get_data_by_language(str(lng)) if lng else None
        if not isinstance(data, dict):
            return False
        return any(js.truthy(b) and not (hasattr(b, "__len__") and len(b) == 0) for b in data.values())

    @staticmethod
    def _assert_separate(method: str, *args: Any) -> None:
        if all(isinstance(a, str) for a in args):
            return
        extra = " and key" if method == "addResource" else ""
        raise TypeError(f"{method}: pass language, namespace{extra} as separate strings")
