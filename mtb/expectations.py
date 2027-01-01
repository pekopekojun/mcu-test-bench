"""Structured checks with per-test evidence, including the first failed check."""

import json
import math
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

import numpy as np

_active = ContextVar("tp_results", default=None)
_PACKAGE = Path(__file__).parent


@contextmanager
def recording(folder, case_id):
    report = dict(schema_version=1, id=case_id, checks=[])
    token = _active.set(report)
    try:
        yield
    finally:
        _active.reset(token)
        (folder / "checks.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )


def encode(value):
    """Convert to strict JSON. Evidence must never fail on a valid comparison."""
    if isinstance(value, np.generic):
        value = value.item()
    elif isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, (bytes, bytearray)):
        return {"hex": value.hex(" ").upper()}
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, (list, tuple)):
        return [encode(v) for v in value]
    if isinstance(value, dict):
        return {str(k): encode(v) for k, v in value.items()}
    if value is None or isinstance(value, (str, int, float)):
        return value
    return repr(value)


def validate_range(minimum, maximum):
    if (
        not all(
            type(x) in (int, float) and math.isfinite(x) for x in (minimum, maximum)
        )
        or minimum > maximum
    ):
        raise ValueError("Expected finite bounds, minimum <= maximum")


def _tp_line():
    """Line of the TP step, also when a helper in mtb makes the check for it."""
    frame = sys._getframe(1)
    while frame and Path(frame.f_code.co_filename).parent == _PACKAGE:
        frame = frame.f_back
    return frame.f_lineno if frame else 0


def _record(ok, **row):
    report = _active.get()
    if report is not None:
        report["checks"].append(
            dict(line=_tp_line(), **row, result="PASS" if ok else "FAIL")
        )


def _check(ok, actual, **condition):
    _record(ok, **condition, actual=encode(actual))
    if not ok:
        raise AssertionError(
            f"{condition['description']}: actual={actual!r}, condition={condition}"
        )


def expect_equal(
    *, actual: object, expected: object, description: str, unit: str = ""
) -> None:
    _check(
        actual == expected,
        actual,
        operator="equal",
        description=description,
        unit=unit,
        expected=encode(expected),
    )


def expect_range(
    *, actual: float, minimum: float, maximum: float, description: str, unit: str = ""
) -> None:
    """Both endpoints are inclusive."""
    validate_range(minimum, maximum)
    _check(
        minimum <= actual <= maximum,
        actual,
        operator="range",
        description=description,
        unit=unit,
        minimum=minimum,
        maximum=maximum,
    )


def record_wait(description, elapsed, timeout, ok):
    _record(
        ok,
        operator="wait",
        unit="ms",
        description=description,
        maximum=timeout,
        actual=elapsed,
    )
