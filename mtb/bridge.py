"""Pico 2 Arm bridge v2. The profile driver remains pico."""

from contextlib import contextmanager

from .deadline import register
from .bench import Bench, RigError, UsbLink

from .faults import FaultInjector, SimPico
from .pico_io import PicoIO
from .sources import integer


def bridge_roles(hw, pins, reference_v):
    """Use the same firmware capability negotiation on hardware and in simulation."""
    register(hw)
    bridge = Bridge(hw)
    roles = dict(uart=bridge, spi=bridge, pulses=bridge)
    if hw.hello.get("target_i2c"):
        roles["i2c_device"] = bridge
    if hw.hello.get("faults") == 1:
        roles["faults"] = FaultInjector(hw)
    if hw.hello.get("virtual") == 1:
        roles["peripheral"] = Peripheral(hw)
    if hw.hello.get("io") == 1:
        io = PicoIO(hw, pins, reference_v)
        roles.update(gpio=io, pwm=io, adc=io, sequence=io)
    return roles


class Bridge:
    def __init__(self, bench):
        self.bench = bench

    def query(self, command):
        return self.bench.line(command)

    def transfer(self, data):
        return self.bench.spi(data)

    def send(self, *, frequency_hz, count, verify_feedback=True):
        return self.bench.pulse(
            hz=frequency_hz, count=count, verify_feedback=verify_feedback
        )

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
        if self.bench.call("virtual", mode=mode, **kw) is not True:
            raise RigError("Peripheral start failed")
        try:
            yield self
        finally:
            if self.bench.call("virtual", mode="stop") is not True:
                raise RigError("Peripheral stop failed")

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
