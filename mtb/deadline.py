"""Per-test Pico output deadline, independent of the test's progress."""

from contextlib import contextmanager
from contextvars import ContextVar
import threading
from .bench import RigError

_active = ContextVar("pico_boards", default=None)


def register(bench):
    boards = _active.get()
    if boards is not None:
        boards.append(bench)


@contextmanager
def collect_boards():
    boards = []
    token = _active.set(boards)
    try:
        yield boards
    finally:
        _active.reset(token)


@contextmanager
def limit(boards, seconds, record):
    if seconds is None:
        yield
        return
    if not boards:
        raise RigError("pico_timeout requires a Pico rig")
    expired = threading.Event()
    reason = f"Pico timeout after {seconds} s"

    def expire():
        expired.set()
        for board in boards:
            board.inhibit()
        try:
            record(reason)
        finally:
            for board in boards:
                try:
                    board.call("release")
                except Exception as exc:
                    record(f"Pico release unconfirmed: {exc!r}")

    timer = threading.Timer(seconds, expire)
    timer.daemon = True
    timer.start()
    try:
        yield
    finally:
        timer.cancel()
        timer.join()
        if expired.is_set():
            raise RigError(reason)
