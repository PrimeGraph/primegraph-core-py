"""The one channel for an error nobody received."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from datetime import datetime, timezone

import pytest
from pydantic import BaseModel

from primegraph_core import DslError, UnhandledError, unhandled_errors


class Sku(BaseModel):
    sku: str


@pytest.fixture(autouse=True)
def subscriptions() -> Iterator[list[Callable[[], None]]]:
    handles: list[Callable[[], None]] = []
    yield handles
    for unsubscribe in handles:
        unsubscribe()
    unhandled_errors.clear()


def stderr_lines(capsys: pytest.CaptureFixture[str]) -> list[str]:
    return [line for line in capsys.readouterr().err.split("\n") if line]


def test_holds_nothing_until_something_is_reported() -> None:
    assert unhandled_errors.last() is None


def test_records_a_dsl_error_with_its_code_payload_place_step_and_time() -> None:
    before = datetime.now(timezone.utc)
    unhandled_errors.report(DslError("not-found", Sku(sku="A-1")), "Checkout", "fetchCart")
    after = datetime.now(timezone.utc)

    record = unhandled_errors.last()
    assert record is not None
    assert record.error.code == "not-found"
    assert record.error.payload == {"sku": "A-1"}
    assert record.place == "Checkout"
    assert record.step == "fetchCart"
    assert before <= record.time <= after


def test_records_a_foreign_error_as_the_standard_error_object() -> None:
    unhandled_errors.report(RuntimeError("socket closed"), "Cart", "load")

    record = unhandled_errors.last()
    assert record is not None
    assert record.error.code == "INTERNAL_ERROR"
    assert record.error.payload == {"code": "INTERNAL_ERROR", "message": "Internal server error"}


def test_prints_one_line_of_the_fixed_shape(capsys: pytest.CaptureFixture[str]) -> None:
    unhandled_errors.report(DslError("not-found", Sku(sku="A-1")), "Checkout", "fetchCart")

    assert stderr_lines(capsys) == [
        '[primegraph] unhandled not-found at Checkout (fetchCart): {"sku":"A-1"}'
    ]


def test_prints_an_instant_payload_as_its_wire_text(capsys: pytest.CaptureFixture[str]) -> None:
    at = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

    unhandled_errors.report(DslError("aborted", at), "Cart", "save")

    assert stderr_lines(capsys) == [
        '[primegraph] unhandled aborted at Cart (save): "2026-01-02T03:04:05Z"'
    ]


def test_prints_null_for_a_payload_json_cannot_render(capsys: pytest.CaptureFixture[str]) -> None:
    unhandled_errors.report(DslError("aborted", object()), "Cart", "save")

    assert stderr_lines(capsys) == ["[primegraph] unhandled aborted at Cart (save): null"]


def test_keeps_only_the_last_report() -> None:
    unhandled_errors.report(DslError("aborted", "first"), "A", "one")
    unhandled_errors.report(DslError("cancelled", "second"), "B", "two")

    record = unhandled_errors.last()
    assert record is not None
    assert (record.error.code, record.place) == ("cancelled", "B")


def test_drops_the_last_report_on_clear() -> None:
    unhandled_errors.report(DslError("aborted", "x"), "A", "one")

    unhandled_errors.clear()

    assert unhandled_errors.last() is None


def test_notifies_a_listener_synchronously_after_the_report_is_recorded(
    subscriptions: list[Callable[[], None]],
) -> None:
    seen: list[tuple[UnhandledError, UnhandledError | None]] = []
    subscriptions.append(
        unhandled_errors.subscribe(lambda record: seen.append((record, unhandled_errors.last())))
    )

    unhandled_errors.report(DslError("aborted", "x"), "A", "one")

    assert len(seen) == 1
    assert seen[0][0].error.code == "aborted"
    assert seen[0][1] is seen[0][0]


def test_stops_notifying_after_unsubscribe(subscriptions: list[Callable[[], None]]) -> None:
    calls: list[str] = []
    unsubscribe = unhandled_errors.subscribe(lambda record: calls.append(record.step))
    subscriptions.append(unsubscribe)

    unhandled_errors.report(DslError("aborted", "x"), "A", "one")
    unsubscribe()
    unsubscribe()
    unhandled_errors.report(DslError("aborted", "y"), "A", "two")

    assert calls == ["one"]


def test_treats_each_subscription_of_the_same_listener_on_its_own(
    subscriptions: list[Callable[[], None]],
) -> None:
    calls: list[str] = []

    def listener(record: UnhandledError) -> None:
        calls.append(record.step)

    first = unhandled_errors.subscribe(listener)
    subscriptions.extend([first, unhandled_errors.subscribe(listener)])

    first()
    unhandled_errors.report(DslError("aborted", "x"), "A", "one")

    assert calls == ["one"]


def test_isolates_a_throwing_listener(
    subscriptions: list[Callable[[], None]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    order: list[str] = []

    def broken(record: UnhandledError) -> None:
        raise RuntimeError("listener broke")

    subscriptions.extend(
        [
            unhandled_errors.subscribe(lambda record: order.append("first")),
            unhandled_errors.subscribe(broken),
            unhandled_errors.subscribe(lambda record: order.append("third")),
        ]
    )

    unhandled_errors.report(DslError("aborted", "x"), "A", "one")

    assert order == ["first", "third"]
    assert stderr_lines(capsys) == [
        '[primegraph] unhandled aborted at A (one): "x"',
        "[primegraph] unhandled error listener failed: listener broke",
    ]
    record = unhandled_errors.last()
    assert record is not None
    assert record.error.code == "aborted"


def test_lets_a_listener_unsubscribe_itself_while_it_is_being_notified(
    subscriptions: list[Callable[[], None]],
) -> None:
    order: list[str] = []
    handles: list[Callable[[], None]] = []

    def once(record: UnhandledError) -> None:
        order.append("self")
        handles[0]()

    handles.append(unhandled_errors.subscribe(once))
    subscriptions.extend(handles)
    subscriptions.append(unhandled_errors.subscribe(lambda record: order.append("other")))

    unhandled_errors.report(DslError("aborted", "x"), "A", "one")
    unhandled_errors.report(DslError("aborted", "y"), "A", "two")

    assert order == ["self", "other", "other"]


def test_calls_listeners_outside_the_lock(subscriptions: list[Callable[[], None]]) -> None:
    entered = threading.Event()
    release = threading.Event()

    def blocking(record: UnhandledError) -> None:
        if record.place == "blocking":
            entered.set()
            release.wait(5)

    subscriptions.append(unhandled_errors.subscribe(blocking))

    def report_blocking() -> None:
        unhandled_errors.report(DslError("aborted", "x"), "blocking", "one")

    def report_free() -> None:
        unhandled_errors.last()
        unhandled_errors.subscribe(lambda record: None)()
        unhandled_errors.report(DslError("cancelled", "y"), "free", "two")

    blocked = threading.Thread(target=report_blocking)
    blocked.start()
    assert entered.wait(5)

    other = threading.Thread(target=report_free)
    other.start()
    other.join(5)
    other_finished = not other.is_alive()
    release.set()
    blocked.join(5)

    assert other_finished


def test_notifies_every_listener_once_per_report_under_concurrent_reports(
    subscriptions: list[Callable[[], None]],
) -> None:
    lock = threading.Lock()
    calls = [0]

    def count(record: UnhandledError) -> None:
        with lock:
            calls[0] += 1

    subscriptions.append(unhandled_errors.subscribe(count))
    threads_count = 8
    per_thread = 50

    def worker(index: int) -> None:
        for _ in range(per_thread):
            unhandled_errors.report(DslError("aborted", index), f"P{index}", "s")

    workers = [threading.Thread(target=worker, args=(i,)) for i in range(threads_count)]
    for thread in workers:
        thread.start()
    for thread in workers:
        thread.join()

    assert calls[0] == threads_count * per_thread
    assert unhandled_errors.last() is not None
