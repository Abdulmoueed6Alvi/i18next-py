"""i18next's log and warning lines, written when debug is on."""

from __future__ import annotations

import logging
import re
from typing import Any

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class Logger:
    """Forwards to a ``logging.Logger`` (default: the "i18next_py" logger), or to any
    object with ``info``, ``warning`` and ``error`` methods passed as ``logger``."""

    def __init__(self, output: Any = None, debug: bool = False, prefix: str = "i18next:") -> None:
        self._output = output
        self.debug = debug
        self.prefix = prefix
        self._seen: dict[str, bool] = {}

    def log(self, *args: Any) -> None:
        self._forward("info", args, debug_only=True)

    def warn(self, *args: Any) -> None:
        self._forward("warning", args, debug_only=True)

    def error(self, *args: Any) -> None:
        self._forward("error", args, debug_only=False)

    def once(self, key: str, level: str, *args: Any) -> None:
        if not self.debug or key in self._seen or len(self._seen) >= 1000:
            return
        self._seen[key] = True
        getattr(self, level)(*args)

    def create(self, name: str) -> Logger:
        return Logger(self._output, debug=self.debug, prefix=f"{self.prefix}:{name}:")

    def _forward(self, level: str, args: tuple[Any, ...], debug_only: bool) -> None:
        if debug_only and not self.debug:
            return
        text = " ".join(_CONTROL.sub(" ", a) if isinstance(a, str) else repr(a) for a in args)
        message = f"{self.prefix} {text}"
        out = self._output if self._output is not None else logging.getLogger("i18next_py")
        fn = getattr(out, level, None) or getattr(out, "warn", None) or out.info
        fn(message)
