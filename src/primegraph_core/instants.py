"""The wire text of a ``date-time`` slot.

An emitted model holds a ``date-time`` as a ``datetime`` and renders it to text
only when it is written as JSON, in the one canonical form every PrimeGraph
target writes: UTC, millisecond precision, a literal ``Z``
(``2024-01-02T03:04:05.000Z``). The slot is annotated::

    Annotated[datetime, PlainSerializer(instant_text, return_type=str, when_used="json")]

so ``model_dump()`` keeps the ``datetime`` and ``model_dump(mode="json")`` writes
the text. It is a module-level function rather than a lambda written at each
slot, so every slot names the same function object.

``instant_value`` and ``day_value`` are the readers of the same slots, placed in
front of the ``datetime`` check. On its own that check takes a number for epoch
seconds and reads a calendar day, or a moment written without an offset, as a
``datetime`` without a zone, which cannot be compared with one that has it.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timezone

from pydantic_core import PydanticKnownError

__all__ = ["day_value", "instant_text", "instant_value"]

_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_MOMENT = re.compile(r"\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}.*")


def instant_text(value: datetime) -> str:
    """The canonical wire text of an instant: UTC, milliseconds, ``Z``.

    Sub-millisecond digits are truncated, not rounded, so the text never names
    a later instant than the one held.
    """
    moment = value.astimezone(timezone.utc)
    # Spelled field by field: ``strftime("%Y")`` leaves a year below 1000
    # unpadded on some platforms, where every other target writes four digits.
    return (
        f"{moment.year:04d}-{moment.month:02d}-{moment.day:02d}"
        f"T{moment.hour:02d}:{moment.minute:02d}:{moment.second:02d}"
        f".{moment.microsecond // 1000:03d}Z"
    )


def instant_value(value: object) -> object:
    """A moment as a ``datetime`` with a zone; UTC where the moment names none."""
    if isinstance(value, str):
        value = _moment_of(value)
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    if value is None:
        return value
    raise PydanticKnownError("datetime_type")


def _moment_of(text: str) -> datetime:
    try:
        if _MOMENT.fullmatch(text) is not None:
            return datetime.fromisoformat(text)
    except ValueError:
        pass
    raise PydanticKnownError("datetime_type")


def day_value(value: object) -> object:
    """A calendar day as its first instant in UTC.

    Wider than what is written: a store that keeps a day as a moment hands the
    moment back, and only its date part is the value.
    """
    if value is None:
        return value
    if isinstance(value, str):
        value = _day_of(value)
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return datetime.combine(value, time.min, timezone.utc)
    raise PydanticKnownError("date_type")


def _day_of(text: str) -> date:
    try:
        if _DAY.fullmatch(text) is not None:
            return date.fromisoformat(text)
        if _MOMENT.fullmatch(text) is not None:
            return datetime.fromisoformat(text).date()
    except ValueError:
        pass
    raise PydanticKnownError("date_type")
