"""``instant_text`` — the one wire text of a ``date-time`` slot."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Annotated

import pytest
from pydantic import BaseModel, BeforeValidator, PlainSerializer, ValidationError

from primegraph_core import day_value, instant_text, instant_value, runtime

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


class Read(BaseModel):
    at: Annotated[datetime, BeforeValidator(runtime.instant_value)]


class ReadDay(BaseModel):
    day: Annotated[datetime, BeforeValidator(runtime.day_value)]


MIDNIGHT = datetime(2026, 1, 2, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-01-02T00:00:00Z", MIDNIGHT),
        ("2026-01-02T02:00:00.000+02:00", MIDNIGHT),
        ("2026-01-02T00:00:00", MIDNIGHT),
        (datetime(2026, 1, 2), MIDNIGHT),
        (MIDNIGHT, MIDNIGHT),
    ],
)
def test_an_instant_is_read_with_its_zone(value: object, expected: datetime) -> None:
    held = Read.model_validate({"at": value}).at

    assert held.tzinfo is not None
    assert held == expected


@pytest.mark.parametrize("value", ["2026-01-02", "2026-01-02T05:00:00Z", date(2026, 1, 2)])
def test_a_calendar_day_is_read_with_a_zone(value: object) -> None:
    held = ReadDay.model_validate({"day": value}).day

    assert held.tzinfo is not None
    assert held == MIDNIGHT


@pytest.mark.parametrize("value", [5, 1.5, True, "5", "", "nope", "20260102", "2026-01-02", "2026-13-01T00:00:00Z"])
def test_what_is_no_instant_is_refused(value: object) -> None:
    with pytest.raises(ValidationError) as refused:
        Read.model_validate({"at": value})

    assert refused.value.errors()[0]["type"] == "datetime_type"


@pytest.mark.parametrize("value", [5, 1.5, True, "5", "", "nope", "20260102", "2026-13-40"])
def test_what_is_no_day_is_refused(value: object) -> None:
    with pytest.raises(ValidationError) as refused:
        ReadDay.model_validate({"day": value})

    assert refused.value.errors()[0]["type"] == "date_type"


def test_a_reader_answers_no_value_unchanged() -> None:
    assert instant_value(None) is None
    assert day_value(None) is None
