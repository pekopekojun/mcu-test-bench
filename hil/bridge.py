"""Pico API v1. Existing firmware and its independent feedback checks are retained."""

from contextlib import contextmanager

from bench import Bench, RigError, SimLink, UsbLink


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
def pico(log, *, port, uid):
    link = UsbLink(port)
    try:
        hw = Bench(link, log)
        if not uid or hw.hello["uid"] != uid:
            raise RigError("Pico UID mismatch")
        try:
            hw.call("release")
            b = Bridge(hw)
            roles = dict(uart=b, spi=b, pulses=b)
            if hw.hello["target_i2c"]:
                roles["i2c_device"] = b
            yield roles
        finally:
            hw.call("release")
    finally:
        link.close()


@contextmanager
def simulated_bridge(log, *, family="a"):
    if family not in ("a", "b"):
        raise ValueError("Unknown simulated DUT")

    class Loopback(SimLink):
        def call(self, op, **args):
            if op == "spi":
                return args["hexdata"]
            return super().call(op, **args)

    b = Bridge(Bench(Loopback(family, "none"), log))
    yield dict(uart=b, spi=b, pulses=b, i2c_device=b)
