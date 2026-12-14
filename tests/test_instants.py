"""``instant_text`` — the one wire text of a ``date-time`` slot."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Annotated

import pytest
from pydantic import BaseModel, PlainSerializer

from primegraph_core import instant_text, runtime

Instant = Annotated[
    datetime,
    PlainSerializer(runtime.instant_text, return_type=str, when_used="json"),
]


class Stamped(BaseModel):
    at: Instant


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc), "2024-01-02T03:04:05.000Z"),
        (datetime(2024, 1, 2, 3, 4, 5, 123000, tzinfo=timezone.utc), "2024-01-02T03:04:05.123Z"),
        (datetime(2024, 1, 2, 3, 4, 5, 123999, tzinfo=timezone.utc), "2024-01-02T03:04:05.123Z"),
        (datetime(1970, 1, 1, tzinfo=timezone.utc), "1970-01-01T00:00:00.000Z"),
        (datetime(7, 3, 4, 5, 6, 7, 8000, tzinfo=timezone.utc), "0007-03-04T05:06:07.008Z"),
        (datetime(999, 12, 31, 23, 59, 59, tzinfo=timezone.utc), "0999-12-31T23:59:59.000Z"),
        (
            datetime(2024, 1, 2, 5, 4, 5, tzinfo=timezone(timedelta(hours=2))),
            "2024-01-02T03:04:05.000Z",
        ),
    ],
)
def test_an_instant_reads_as_utc_milliseconds_and_z(value: datetime, expected: str) -> None:
    assert instant_text(value) == expected


def test_a_model_keeps_the_instant_and_writes_the_text_only_as_json() -> None:
    held = Stamped.model_validate({"at": "2024-01-02T03:04:05Z"})

    assert held.model_dump() == {"at": datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc)}
    assert held.model_dump(mode="json") == {"at": "2024-01-02T03:04:05.000Z"}
    assert held.model_dump_json() == '{"at":"2024-01-02T03:04:05.000Z"}'
