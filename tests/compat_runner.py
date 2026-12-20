"""Runs the scenarios of tests/js/compat.mjs with this library, so the results can be
compared with what i18next itself returned."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from i18next_py import UNDEFINED, Details, I18next
from i18next_py._js import make_string, number_to_s, to_js_string

JS_DIR = Path(__file__).parent / "js"
UNDEF = {"$undefined": True}

IGNORED_OPT_KEYS = {
    "interpolationkey", "lng", "lngs", "ns", "count", "context", "replace", "defaultValue", "formatParams",
    "interpolation", "returnObjects", "joinArrays", "keyPrefix", "nsSeparator", "keySeparator", "ordinal",
}  # fmt: skip


def js_json(value: Any) -> str:
    """JSON.stringify for plain data (numbers in JavaScript form)."""
    if value is None or value is UNDEFINED:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return number_to_s(value) if math.isfinite(value) else "null"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(js_json(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ",".join(f"{json.dumps(str(k), ensure_ascii=False)}:{js_json(v)}" for k, v in value.items()) + "}"
    return json.dumps(str(value))


def _fixed(v: Any, _lng: Any, o: dict[str, Any]) -> str:
    try:
        num = float(v)
    except (TypeError, ValueError):
        num = math.nan
    digits = int(o.get("digits", 2))
    return "NaN" if math.isnan(num) else f"{num:.{digits}f}"


def _opt(v: Any, _lng: Any, o: dict[str, Any]) -> str:
    pairs = sorted(
        (k, x) for k, x in o.items() if k not in IGNORED_OPT_KEYS and not isinstance(x, (dict, list)) and x is not None
    )
    return f"{to_js_string(v)}|{js_json([[k, x] for k, x in pairs])}"


FORMATTERS = {
    "uppercase": lambda v, _l, _o: to_js_string(v).upper(),
    "wrap": lambda v, _l, o: f"{o.get('left', '(')}{to_js_string(v)}{o.get('right', ')')}",
    "lng": lambda v, l, _o: f"{to_js_string(v)}@{make_string(l)}",
    "fixed": _fixed,
    "opt": _opt,
}


def node_available() -> bool:
    return shutil.which("node") is not None and (JS_DIR / "node_modules" / "i18next").is_dir()


def node(*args: str) -> Any:
    out = subprocess.run(
        ["node", str(JS_DIR / "compat.mjs"), *args], capture_output=True, text=True, encoding="utf-8", check=False
    )
    if out.returncode != 0:
        raise RuntimeError(f"compat.mjs failed: {out.stderr}")
    return json.loads(out.stdout)


def build(init: dict[str, Any], log: list[Any]) -> I18next:
    opts = dict(init)
    if opts.get("missingKeyHandler") == "$record":
        opts["missingKeyHandler"] = lambda lngs, ns, key, fallback, update, _o: log.append(
            [lngs, ns, key, fallback, update]
        )
    if opts.get("parseMissingKeyHandler") == "$parse":
        opts["parseMissingKeyHandler"] = lambda key, dv, _o: (
            f"PARSED:{key}:{'undefined' if dv is None else to_js_string(dv)}"
        )
    if opts.get("missingInterpolationHandler") == "$mih":
        opts["missingInterpolationHandler"] = lambda _s, m, _o: f"MISSING({m[1]})"
    if opts.get("returnedObjectHandler") == "$roh":
        opts["returnedObjectHandler"] = lambda key, value, _o: f"OBJECT:{key}:{len(value)}"
    interp = opts.get("interpolation")
    if isinstance(interp, dict) and interp.get("escape") == "$upper":
        opts["interpolation"] = {**interp, "escape": lambda s: to_js_string(s).upper()}
    inst = I18next(opts)
    inst.add_post_processor("reverse", lambda v, *_: v[::-1] if isinstance(v, str) else v)
    inst.add_post_processor("bracket", lambda v, *_: f"[{make_string(v)}]")
    for name, fn in FORMATTERS.items():
        inst.add_formatter(name, fn)
    return inst


def _call(inst: I18next, log: list[Any], method: str, args: list[Any]) -> Any:
    if method == "t":
        return inst.t(*args)
    if method == "exists":
        return inst.exists(*args)
    if method == "changeLanguage":
        inst.change_language(args[0] if args else None)
        return None
    if method == "fixedT":
        return inst.get_fixed_t(*args[0])(*args[1:])
    if method == "dir":
        return inst.dir(args[0] if args else None)
    if method == "state":
        return {"language": inst.language, "languages": inst.languages, "resolvedLanguage": inst.resolved_language}
    if method == "missing":
        out = list(log)
        log.clear()
        return out
    if method == "getResource":
        return inst.store.get_resource(*args)
    if method == "addResourceBundle":
        inst.add_resource_bundle(*args)
        return None
    if method == "addResource":
        inst.add_resource(*args)
        return None
    if method == "store":
        return inst.store.data
    raise ValueError(f"unknown call {method}")


def run_case(case: dict[str, Any]) -> list[Any]:
    log: list[Any] = []
    inst = build(case["init"], log)
    results = []
    for method, *args in case["calls"]:
        try:
            results.append(clean(_call(inst, log, method, args)))
        except Exception as e:  # noqa: BLE001 - i18next's throw becomes {"$error": true}
            if os.environ.get("COMPAT_DEBUG"):
                import traceback

                traceback.print_exception(e)
            results.append({"$error": True})
    return results


def clean(value: Any) -> Any:
    if value is UNDEFINED:
        return UNDEF
    if isinstance(value, Details):
        return {
            "res": clean(value.res),
            "usedKey": value.used_key,
            "exactUsedKey": value.exact_used_key,
            "usedLng": value.used_lng,
            "usedNS": value.used_ns,
            "usedParams": clean(value.used_params),
        }
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, float) and math.isfinite(value) and value == math.floor(value) and abs(value) < 2**53:
        return int(value)
    return value


def same(a: Any, b: Any, nested: bool = False) -> bool:
    """Values compare like JSON: 2 == 2.0. Inside objects, undefined (from JS) and None match."""
    if nested and all(x is None or x == UNDEF for x in (a, b)):
        return True
    if isinstance(a, dict):
        return isinstance(b, dict) and sorted(a) == sorted(b) and all(same(v, b[k], True) for k, v in a.items())
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(same(v, b[i], nested) for i, v in enumerate(a))
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)):
        if not isinstance(b, (int, float)):
            return False
        return a == b or (isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b))
    return bool(a == b)
