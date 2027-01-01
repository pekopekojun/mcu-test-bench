"""Limits apply equally to simulated and physical outputs."""

import math
from contextlib import contextmanager

from .bench import RigError


def bounded(value, low, high):
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or not low <= value <= high
    ):
        raise ValueError(f"{value!r} outside {low}..{high}")
    return value


def integer(value, low, high):
    if type(value) is not int:
        raise ValueError("Integer required")
    return bounded(value, low, high)


class WaveSource:
    def __init__(self, max_v):
        self.max_v = bounded(max_v, 0.01, 5)
        self.active = False

    def square(self, *, frequency_hz, duty_percent, low_v, high_v):
        bounded(frequency_hz, 1, 1e6)
        bounded(duty_percent, 1, 99)
        bounded(low_v, 0, self.max_v)
        bounded(high_v, 0, self.max_v)
        if high_v <= low_v:
            raise ValueError("high_v must exceed low_v")
        return self._output(frequency_hz, duty_percent, low_v, high_v)

    def dc(self, *, voltage_v):
        bounded(voltage_v, 0, self.max_v)
        return self._output(0, 0, voltage_v, voltage_v)

    @contextmanager
    def _output(self, *settings):
        if self.active:
            raise RigError("AWG already in use")
        self.active = True
        try:
            self.start(*settings)
            yield
        finally:
            self.stop()
            self.active = False


class Supply:
    def __init__(self, max_v, max_a):
        self.max_v = bounded(max_v, 0.01, 5)
        self.max_a = bounded(max_a, 0.001, 3)
        self.active = False

    @contextmanager
    def supply(self, *, voltage_v, current_limit_a):
        bounded(voltage_v, 0.01, self.max_v)
        bounded(current_limit_a, 0.001, self.max_a)
        if self.active:
            raise RigError("Supply already in use")
        self.active = True
        try:
            self.start(voltage_v, current_limit_a)
            yield
        finally:
            self.stop()
            self.active = False
