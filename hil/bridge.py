"""Pico API v1. Existing firmware and its independent feedback checks are retained."""

from contextlib import contextmanager

from bench import Bench, RigError, UsbLink

from .faults import FaultInjector, SimPico
from .pico_io import PicoIO


def io_roles(bench, pins, reference_v):
    io = PicoIO(bench, pins, reference_v)
    return dict(gpio=io, pwm=io, adc=io, sequence=io)


class Bridge:
    def __init__(self, bench):
        self.bench = bench

    def query(self, command):
        return self.bench.line(command)

    def transfer(self, data):
        return self.bench.spi(data)

    def send(self, *, frequency_hz, count):
        self.bench.pulse(hz=frequency_hz, count=count)

    def set_register(self, reg, value):
        self.bench.set_register(reg, value)


@contextmanager
def pico(log, *, port, uid, pins=None, reference_v=3.3):
    link = UsbLink(port)
    try:
        hw = Bench(link, log)
        if not uid or hw.hello["uid"] != uid:
            raise RigError("Pico UID mismatch")
        try:
            hw.call("release")
            b = Bridge(hw)
            roles = dict(uart=b, spi=b, pulses=b)
            if hw.hello.get("virtual") == 1:
                roles["peripheral"] = Peripheral(hw)
            if hw.hello.get("io") == 1:
                roles.update(io_roles(hw, pins, reference_v))
            if hw.hello["target_i2c"]:
                roles["i2c_device"] = b
            if hw.hello.get("faults") == 1:
                roles["faults"] = FaultInjector(hw)
            yield roles
        finally:
            hw.call("release")
    finally:
        link.close()


@contextmanager
def simulated_bridge(log, *, family="a", pins=None, reference_v=3.3):
    if family not in ("a", "b"):
        raise ValueError("Unknown simulated DUT")

    b = Bridge(Bench(SimPico(family), log))
    yield dict(
        **io_roles(b.bench, pins, reference_v),
        peripheral=Peripheral(b.bench),
        uart=b,
        spi=b,
        pulses=b,
        i2c_device=b,
        faults=FaultInjector(b.bench),
    )


class Peripheral:
    def __init__(self, bench):
        self.bench = bench

    @contextmanager
    def _active(self, mode, **kw):
        if self.bench.call("virtual", mode=mode, **kw) is not True:
            raise RigError("Peripheral start failed")
        try:
            yield self
        finally:
            if self.bench.call("virtual", mode="stop") is not True:
                raise RigError("Peripheral stop failed")

    def spi_slave(self, *, reply):
        from .sources import integer

        return self._active("spi", reply=integer(reply, 0, 255))

    def received(self):
        from .sources import integer

        v = self.bench.call("virtual", mode="received")
        return None if v is None else integer(v, 0, 255)

    def _rotate(self, mode, frequency_hz, reverse):
        from .sources import integer

        if type(reverse) is not bool:
            raise ValueError("Expected direction flag")
        return self._active(
            mode, hz=integer(frequency_hz, 1000, 100000), reverse=reverse
        )

    def encoder(self, *, frequency_hz, reverse=False):
        return self._rotate("ab", frequency_hz, reverse)

    def hall(self, *, frequency_hz, reverse=False):
        return self._rotate("hall", frequency_hz, reverse)
