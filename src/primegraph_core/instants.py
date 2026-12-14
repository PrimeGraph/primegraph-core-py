"""The wire text of a ``date-time`` slot.

An emitted model holds a ``date-time`` as a ``datetime`` and renders it to text
only when it is written as JSON, in the one canonical form every PrimeGraph
target writes: UTC, millisecond precision, a literal ``Z``
(``2024-01-02T03:04:05.000Z``). The slot is annotated::

    Annotated[datetime, PlainSerializer(instant_text, return_type=str, when_used="json")]

so ``model_dump()`` keeps the ``datetime`` and ``model_dump(mode="json")`` writes
the text. It is a module-level function rather than a lambda written at each
slot, so every slot names the same function object.
"""

from __future__ import annotations

from datetime import datetime, timezone

__all__ = ["instant_text"]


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
