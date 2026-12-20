"""on / off / once / emit, like i18next's EventEmitter."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


class EventEmitter:
    def __init__(self) -> None:
        self._observers: dict[str, list[Callable[..., Any]]] = {}

    def on(self, events: str, listener: Callable[..., Any]) -> EventEmitter:
        """Calls listener(*args) for each space-separated event; "*" gets (event, *args)."""
        for event in str(events).split(" "):
            if event:
                self._observers.setdefault(event, []).append(listener)
        return self

    def off(self, event: str, listener: Callable[..., Any] | None = None) -> EventEmitter:
        if listener is None:
            self._observers.pop(str(event), None)
        else:
            lst = self._observers.get(str(event), [])
            if listener in lst:
                lst.remove(listener)
        return self

    def once(self, event: str, listener: Callable[..., Any]) -> EventEmitter:
        def wrapper(*args: Any) -> None:
            self.off(event, wrapper)
            listener(*args)

        return self.on(event, wrapper)

    def emit(self, event: str, *args: Any) -> None:
        for listener in list(self._observers.get(str(event), [])):
            listener(*args)
        for listener in list(self._observers.get("*", [])):
            listener(str(event), *args)
