"""Ideal, wired loopback for TP development. Does not predict electrical performance."""

from contextlib import contextmanager

import numpy as np

from .bench import RigError

from .bridge import simulated_bridge
from .debug import Debug, SimCore
from .sources import Supply, WaveSource, integer
from .wave import Wave


class Loopback(WaveSource):
    signal = None

    def start(self, *settings):
        self.signal = settings

    def stop(self):
        self.signal = None

    def capture(self):
        rate = 2_000_000
        t = np.arange(4096) / rate
        hz, duty, low, high = self.signal or (0, 0, 0, 0)
        return Wave(np.where((t * hz) % 1 < duty / 100, high, low), rate)

    def capture_lines(self, lines, *, on_armed=None):
        if on_armed is not None:
            raise RigError("Simulated burst requires capture_bit")
        # 20 kHz complementary pair with 1 us blanking. D0 follows the generator.
        rate = 50_000_000
        ticks = np.arange(10000)
        phase = ticks % 2500
        hz, duty, low, high = self.signal or (0, 0, 0, 0)
        signals = {
            0: np.where((ticks * hz / rate) % 1 < duty / 100, high, low) > 1.5,
            2: (phase >= 50) & (phase < 1250),
            3: phase >= 1300,
        }
        idle = np.zeros_like(ticks)
        return [Wave(signals.get(ch, idle), rate, "bit") for ch in lines]

    def capture_bit(self, *, line, on_armed=None):
        integer(line, 0, 15)
        if on_armed is not None:
            self.burst = None
            on_armed()
            if line != 1 or self.burst is None:
                raise RigError("No simulated trigger on the requested line")
            hz, count = self.burst
            phase = (np.arange(4096) - 512) * hz / 2_000_000
            return Wave(
                (phase >= 0) & (phase < count) & ((phase % 1) < 0.5), 2_000_000, "bit"
            )
        if line in (2, 3):
            return self.capture_lines([line])[0]
        wave = self.capture()
        return Wave(
            wave.samples > 1.5 if line == 0 else np.zeros_like(wave.samples),
            wave.rate_hz,
            "bit",
        )


class SimPower(Supply):
    voltage = 0

    def start(self, v, a):
        self.voltage = v

    def stop(self):
        self.voltage = 0

    def measure_voltage_v(self):
        return self.voltage


@contextmanager
def simulated_lab(log, *, pins=None, reference_v=3.3):
    instrument = Loopback(3.3)
    with simulated_bridge(log, pins=pins, reference_v=reference_v) as roles:
        bridge = roles["pulses"]

        class WiredPulses:
            def send(self, *, frequency_hz, count, verify_feedback=True):
                samples = bridge.send(
                    frequency_hz=frequency_hz,
                    count=count,
                    verify_feedback=verify_feedback,
                )
                instrument.burst = (frequency_hz, count)
                return samples

        roles.update(
            debug=Debug(SimCore(), log),
            scope=instrument,
            awg=instrument,
            logic=instrument,
            power=SimPower(3.3, 0.5),
            pulses=WiredPulses(),
        )
        yield roles


class UARTJumper:
    """Route GP0 TX to GP1 RX, with an open wire yielding no received characters."""

    def __init__(self, connected=True):
        self.connected = connected

    def transfer(self, text):
        return text if self.connected else ""
