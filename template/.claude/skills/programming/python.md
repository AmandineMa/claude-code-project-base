# The Python part

This part shows how the rules of [the skill's main file](SKILL.md) are kept in Python, and adds the rules that Python needs. The examples come from an invented service that books rooms. Its package is named `app`, and its tests run with pytest.

## 1. Layout

```text
src/app/core/       business rules: value objects, entities, ports, use cases
src/app/adapters/   one module for each outside system
src/app/entry/      entry points: commands, routes, scheduled jobs
tests/              the tests, with their shared setup in tests/conftest.py
```

Importing a module runs no work: the module only defines names. A script does its work in a function `main`, which it calls under `if __name__ == "__main__":`. Its tests import its functions and call them.

## 2. Value objects

A value object is a frozen dataclass that checks its value in `__post_init__`. It defines each operator its callers use, and its tests use each one. A total over value objects starts from the type's own zero. Without a start value, `sum()` starts from the integer 0. `0 + Duration(30)` then raises `TypeError`.

```python
# src/app/core/duration.py
from dataclasses import dataclass


@dataclass(frozen=True)
class Duration:
    """A length of time in whole minutes, never negative."""

    minutes: int

    def __post_init__(self) -> None:
        if type(self.minutes) is not int or self.minutes < 0:
            raise ValueError(f"a duration is a whole number of minutes, 0 or more; got {self.minutes!r}")

    def __add__(self, other: "Duration") -> "Duration":
        return Duration(self.minutes + other.minutes)


def total(durations: list[Duration]) -> Duration:
    return sum(durations, start=Duration(0))
```

`pytest.mark.parametrize` turns tests that differ only in their values into one test over a table of cases. The cases of the first test follow [the skill's rule on collections](SKILL.md#10-tests), item 3.

```python
# tests/test_duration.py
import pytest

from app.core.duration import Duration, total


@pytest.mark.parametrize("minutes, expected", [([], 0), ([30], 30), ([30, 45, 15], 90)])
def test_total_adds_every_duration(minutes, expected):
    assert total([Duration(m) for m in minutes]) == Duration(expected)


@pytest.mark.parametrize("bad", [-1, 1.5, "30", True])
def test_a_duration_refuses_what_is_not_whole_minutes(bad):
    with pytest.raises(ValueError):
        Duration(bad)
```

## 3. Ports, use cases and in-memory stand-ins

A port is an abstract class of the core: it derives from `abc.ABC`, and marks each method `@abstractmethod`. An adapter or a stand-in that lacks a method of the port raises `TypeError` when it is made. The tests then show the gap at once. The core also defines the error that the port raises, here `StoreError`.

```python
# src/app/core/bookings.py
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


class BookingError(Exception):
    """A booking that the rules refuse."""


class StoreError(Exception):
    """The store could not be reached, or gave an answer that cannot be read."""


@dataclass(frozen=True)
class Booking:
    room: str
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.end <= self.start:
            raise BookingError(f"a booking ends after it starts; got {self.start} to {self.end}")

    def overlaps(self, other: "Booking") -> bool:
        return self.room == other.room and self.start < other.end and other.start < self.end


class BookingStore(ABC):
    """The port for storage, in the core's words. Its methods raise StoreError."""

    @abstractmethod
    def bookings_for(self, room: str) -> list[Booking]: ...

    @abstractmethod
    def add(self, booking: Booking) -> None: ...


def book(store: BookingStore, booking: Booking) -> Booking:
    """The use case: save the booking unless it overlaps another in the same room."""
    for existing in store.bookings_for(booking.room):
        if booking.overlaps(existing):
            raise BookingError(f"room {booking.room} is taken from {existing.start} to {existing.end}")
    store.add(booking)
    return booking
```

The in-memory stand-in is a fixture of `tests/conftest.py`. Every test of the core uses it:

```python
# tests/conftest.py
import pytest

from app.core.bookings import Booking, BookingStore


class InMemoryBookingStore(BookingStore):
    def __init__(self) -> None:
        self.saved: list[Booking] = []

    def bookings_for(self, room: str) -> list[Booking]:
        return [booking for booking in self.saved if booking.room == room]

    def add(self, booking: Booking) -> None:
        self.saved.append(booking)


@pytest.fixture
def store() -> InMemoryBookingStore:
    return InMemoryBookingStore()
```

```python
# tests/test_bookings.py
from datetime import datetime

import pytest

from app.core.bookings import Booking, BookingError, book


def at(hour: int) -> datetime:
    return datetime(2030, 1, 7, hour)


def test_a_free_room_is_booked(store):
    book(store, Booking("A", at(9), at(10)))
    assert store.saved == [Booking("A", at(9), at(10))]


def test_an_overlapping_booking_is_refused_and_not_saved(store):
    book(store, Booking("A", at(9), at(11)))
    with pytest.raises(BookingError):
        book(store, Booking("A", at(10), at(12)))
    assert len(store.saved) == 1


def test_back_to_back_bookings_and_other_rooms_do_not_overlap(store):
    for booking in (Booking("A", at(9), at(10)), Booking("A", at(10), at(11)), Booking("B", at(9), at(10))):
        book(store, booking)
    assert len(store.saved) == 3


def test_a_booking_that_ends_before_it_starts_is_refused():
    with pytest.raises(BookingError):
        Booking("A", at(10), at(9))
```

## 4. Adapters

The adapter below implements the port over a web service. It takes the function that sends a request as a parameter.

The tests pass a stand-in that records each request; the entry point passes `web_send`, which sends it over the network. The adapter turns the service's names into the core's types, and each failure into `StoreError`, with the original attached by `raise ... from`.

```python
# src/app/adapters/booking_api.py
import json
from collections.abc import Callable
from datetime import datetime
from urllib.request import Request, urlopen

from app.core.bookings import Booking, BookingStore, StoreError

Send = Callable[[str, str, bytes | None], bytes]  # (method, path, body) -> the body of the answer


def web_send(base_url: str, key: str) -> Send:
    def send(method: str, path: str, body: bytes | None) -> bytes:
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        with urlopen(Request(base_url + path, data=body, method=method, headers=headers), timeout=10) as answer:
            return answer.read()

    return send


class ApiBookingStore(BookingStore):
    def __init__(self, send: Send) -> None:
        self._send = send

    def bookings_for(self, room: str) -> list[Booking]:
        answer = self._call("GET", f"/rooms/{room}/bookings", None)
        try:
            return [Booking(row["room_id"], datetime.fromisoformat(row["from"]), datetime.fromisoformat(row["to"]))
                    for row in json.loads(answer)]
        except (ValueError, KeyError, TypeError) as err:
            raise StoreError(f"the answer to GET /rooms/{room}/bookings cannot be read: {err}") from err

    def add(self, booking: Booking) -> None:
        row = {"room_id": booking.room, "from": booking.start.isoformat(), "to": booking.end.isoformat()}
        self._call("POST", "/bookings", json.dumps(row).encode())

    def _call(self, method: str, path: str, body: bytes | None) -> bytes:
        try:
            return self._send(method, path, body)
        except OSError as err:  # urllib's URLError and HTTPError are both OSError
            raise StoreError(f"{method} {path} failed: {err}") from err
```

```python
# tests/test_booking_api.py
import json
from datetime import datetime

import pytest

from app.adapters.booking_api import ApiBookingStore
from app.core.bookings import Booking, StoreError

NINE, TEN = datetime(2030, 1, 7, 9), datetime(2030, 1, 7, 10)


class RecordingSend:
    """A stand-in for the network: it records each request and gives one fixed answer."""

    def __init__(self, answer: bytes = b"") -> None:
        self.answer = answer
        self.requests: list[tuple] = []

    def __call__(self, method, path, body):
        self.requests.append((method, path, json.loads(body) if body else None))
        return self.answer


def refuse(method, path, body):
    raise OSError("connection refused")


def test_the_services_names_become_a_booking():
    send = RecordingSend(b'[{"room_id": "A", "from": "2030-01-07T09:00", "to": "2030-01-07T10:00"}]')
    assert ApiBookingStore(send).bookings_for("A") == [Booking("A", NINE, TEN)]
    assert send.requests == [("GET", "/rooms/A/bookings", None)]


def test_a_booking_is_sent_in_the_services_names():
    send = RecordingSend()
    ApiBookingStore(send).add(Booking("A", NINE, TEN))
    assert send.requests == [("POST", "/bookings", {"room_id": "A", "from": NINE.isoformat(), "to": TEN.isoformat()})]


@pytest.mark.parametrize("send", [refuse, RecordingSend(b'{"error": "no such room"}'), RecordingSend(b"<html>")])
def test_each_failure_of_the_service_becomes_a_store_error(send):
    with pytest.raises(StoreError):
        ApiBookingStore(send).bookings_for("A")
```

A test that needs the real service reads the service's address and key from the environment. Without them, it is skipped, with a reason that names what it needs:

```python
# tests/test_booking_api_live.py
import os

import pytest

from app.adapters.booking_api import ApiBookingStore, web_send

URL, KEY = os.environ.get("BOOKING_API_URL"), os.environ.get("BOOKING_API_KEY")


@pytest.mark.skipif(not (URL and KEY), reason="needs BOOKING_API_URL and BOOKING_API_KEY, the service's test address and key")
def test_the_service_answers_with_a_list_of_bookings():
    assert isinstance(ApiBookingStore(web_send(URL, KEY)).bookings_for("A"), list)
```

## 5. Entry points

The function `main` takes its arguments and the store, and returns the exit code. The block under `if __name__ == "__main__":` is the one place that builds the real adapter, from the environment. The tests call `main` with the stand-in.

```python
# src/app/entry/book_room.py
"""Book a room: book_room ROOM START END, with times written as 2030-01-07T09:00."""
import argparse
import os
import sys
from datetime import datetime

from app.adapters.booking_api import ApiBookingStore, web_send
from app.core.bookings import Booking, BookingError, BookingStore, StoreError, book


def main(argv: list[str], store: BookingStore) -> int:
    parser = argparse.ArgumentParser(prog="book_room")
    parser.add_argument("room")
    parser.add_argument("start", type=datetime.fromisoformat)
    parser.add_argument("end", type=datetime.fromisoformat)
    args = parser.parse_args(argv)
    try:
        book(store, Booking(args.room, args.start, args.end))
    except (BookingError, StoreError) as err:
        print(f"not booked: {err}", file=sys.stderr)
        return 1
    print(f"booked room {args.room}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], ApiBookingStore(web_send(os.environ["BOOKING_API_URL"], os.environ["BOOKING_API_KEY"]))))
```

```python
# tests/test_book_room.py
from app.entry.book_room import main


def test_a_refused_booking_exits_1_and_says_why(store, capsys):
    assert main(["A", "2030-01-07T09:00", "2030-01-07T11:00"], store) == 0
    assert main(["A", "2030-01-07T10:00", "2030-01-07T12:00"], store) == 1
    assert "not booked: room A is taken" in capsys.readouterr().err
```

## 6. The test of the import rule

The import rule of the examples reads: "No module under `src/app/core/` imports from `app.adapters` or `app.entry`." The test below checks it. It reads each module of the core with `ast`, from the standard library, so it needs no other tool. It reads relative imports as well as absolute ones.

```python
# tests/test_import_rule.py
"""The import rule: no module under src/app/core imports from app.adapters or app.entry."""
import ast
import pathlib

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
OUTER = {"app.adapters", "app.entry"}


def imported_names(path: pathlib.Path):
    package = ".".join(path.relative_to(SRC).parent.parts)
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package.rsplit(".", node.level - 1)[0] if node.level else ""
            module = ".".join(part for part in (base, node.module) if part)
            yield module
            yield from (f"{module}.{alias.name}" for alias in node.names)


def test_the_core_imports_no_outer_layer():
    found = [f"{path.name}: {name}" for path in sorted((SRC / "app" / "core").rglob("*.py"))
             for name in imported_names(path) if ".".join(name.split(".")[:2]) in OUTER]
    assert found == []
```

## 7. Asynchronous code

Without a plugin for it, pytest does not run a test written as `async def`; pytest 9.1 fails such a test. Write the test as a plain function that runs the coroutine with `asyncio.run`. A project whose suite already uses a plugin for asynchronous tests follows that plugin's form instead.

```python
# src/app/core/reminders.py
from abc import ABC, abstractmethod


class Mailer(ABC):
    @abstractmethod
    async def send(self, to: str, text: str) -> None: ...


async def remind(mailer: Mailer, guests: list[str]) -> int:
    for guest in guests:
        await mailer.send(guest, "Your room is booked for tomorrow.")
    return len(guests)
```

```python
# tests/test_reminders.py
import asyncio

from app.core.reminders import Mailer, remind


class InMemoryMailer(Mailer):
    def __init__(self) -> None:
        self.sent: list[str] = []

    async def send(self, to: str, text: str) -> None:
        self.sent.append(to)


def test_each_guest_gets_one_reminder():
    mailer = InMemoryMailer()
    assert asyncio.run(remind(mailer, ["ana@example.org", "li@example.org"])) == 2
    assert mailer.sent == ["ana@example.org", "li@example.org"]
```

## 8. Errors in Python

1. Catch the narrowest class that covers the failure, e.g., `OSError` for the network. A bare `except:` is never written.
2. `raise NewError(...) from err` keeps the original error attached to the new one.
3. The core's errors are classes of the core, e.g., `BookingError` above, so that the entry point can catch them by name.

## 9. Types

The type annotations that [the skill's rule on types](SKILL.md#11-types-lint-and-format) asks for are Python's type hints, as in the examples above.
