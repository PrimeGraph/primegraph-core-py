"""The one point every generated package hands an error nobody received.

It lives in the core because the core is the one distribution an environment
installs once: a channel declared per package would split a graph's unhandled
errors across as many channels as it has packages. It only keeps the last
record, prints it and notifies the listeners; what happens next is the graph's
business. Nothing is installed on import — the channel receives only what
PrimeGraph code reports to it.
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from pydantic import TypeAdapter

from primegraph_core.errors import DslErrorView, _arrived_error

__all__ = ["UnhandledError", "UnhandledErrorListener", "unhandled_errors"]

_PREFIX = "[primegraph]"
_JSON: TypeAdapter[Any] = TypeAdapter(Any)


@dataclass(frozen=True, slots=True)
class UnhandledError:
    """The ``{code, payload}`` view with the payload in its wire form, the graph
    element the error escaped from, the step that was running, and when."""

    error: DslErrorView[Any]
    place: str
    step: str
    time: datetime


UnhandledErrorListener = Callable[[UnhandledError], None]


def _payload_json(payload: Any) -> str:
    try:
        return _JSON.dump_json(payload, by_alias=True).decode("utf-8")
    except Exception:
        return "null"


class _UnhandledErrors:
    __slots__ = ("_last", "_listeners", "_lock", "_next_token")

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last: UnhandledError | None = None
        self._next_token = 0
        # A fresh token per subscription, so the same listener subscribed twice
        # is two subscriptions and each handle removes only its own.
        self._listeners: dict[int, UnhandledErrorListener] = {}

    def report(self, error: Exception, place: str, step: str) -> None:
        # The same payload the error would contribute to a catch: a DSL raise
        # its own wire form, anything else the standard error object of its code.
        code, payload = _arrived_error(error)
        record = UnhandledError(
            error=DslErrorView(code, payload),
            place=place,
            step=step,
            time=datetime.now(timezone.utc),
        )
        with self._lock:
            self._last = record
            snapshot = list(self._listeners.values())
        print(
            f"{_PREFIX} unhandled {code} at {place} ({step}): {_payload_json(payload)}",
            file=sys.stderr,
        )
        # Outside the lock, so a listener may report, subscribe or block without
        # holding up another thread. A listener failure is printed rather than
        # reported, so a listener that keeps failing cannot feed the channel its
        # own failures.
        for listener in snapshot:
            try:
                listener(record)
            except Exception as failure:
                print(f"{_PREFIX} unhandled error listener failed: {failure}", file=sys.stderr)

    def last(self) -> UnhandledError | None:
        with self._lock:
            return self._last

    def subscribe(self, listener: UnhandledErrorListener) -> Callable[[], None]:
        """Returns the call that removes this one subscription; calling it again
        does nothing."""
        with self._lock:
            token = self._next_token
            self._next_token += 1
            self._listeners[token] = listener

        def unsubscribe() -> None:
            with self._lock:
                self._listeners.pop(token, None)

        return unsubscribe

    def clear(self) -> None:
        with self._lock:
            self._last = None


unhandled_errors = _UnhandledErrors()
