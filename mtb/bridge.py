"""Open a Pico 2, or its simulation, and provide all of its roles."""

from contextlib import contextmanager

from .bench import Bench, RigError, UsbLink
from .deadline import register
from .faults import FaultInjector
from .pico_io import PicoIO
from .sim_pico import SimPico
from .sources import integer


def bridge_roles(hw, pins, reference_v):
    """Every role of one Pico. Bench has already required the exact firmware version."""
    register(hw)
    io = PicoIO(hw, pins, reference_v)
    return dict(
        uart=hw,
        spi=hw,
        pulses=hw,
        i2c_device=hw,
        faults=FaultInjector(hw),
        peripheral=Peripheral(hw),
        gpio=io,
        pwm=io,
        adc=io,
        sequence=io,
    )


@contextmanager
def pico(log, *, port, uid, pins=None, reference_v=3.3):
    link = UsbLink(port)
    try:
        hw = Bench(link, log)
        if not uid or hw.hello["uid"] != uid:
            raise RigError("Pico UID mismatch")
        try:
            hw.call("release")
            yield bridge_roles(hw, pins, reference_v)
        finally:
            hw.call("release")
    finally:
        link.close()


@contextmanager
def simulated_bridge(log, *, pins=None, reference_v=3.3):
    yield bridge_roles(Bench(SimPico(), log), pins, reference_v)


class Peripheral:
    def __init__(self, bench):
        self.bench = bench

    @contextmanager
    def _active(self, mode, **kw):
        self.bench.command("virtual", mode=mode, **kw)
        try:
            yield self
        finally:
            self.bench.command("virtual", mode="stop")

    def spi_slave(self, *, reply):
        return self._active("spi", reply=integer(reply, 0, 255))

    def received(self):
        v = self.bench.call("virtual", mode="received")
        return None if v is None else integer(v, 0, 255)

    def _rotate(self, mode, frequency_hz, reverse):
        if type(reverse) is not bool:
            raise ValueError("Expected direction flag")
        return self._active(
            mode, hz=integer(frequency_hz, 1000, 100000), reverse=reverse
        )

    def encoder(self, *, frequency_hz, reverse=False):
        return self._rotate("ab", frequency_hz, reverse)

    def hall(self, *, frequency_hz, reverse=False):
        return self._rotate("hall", frequency_hz, reverse)
