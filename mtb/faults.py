"""Bounded single-frame stimuli. The DUT reports errors over a separate channel."""

from contextlib import contextmanager

from .bench import RigError


class FaultInjector:
    def __init__(self, bench):
        self.bench = bench
        self.offline = False

    def uart_frame(self, *, value, error="none"):
        if (
            type(value) is not int
            or not 0 <= value <= 255
            or error not in ("none", "parity", "framing")
        ):
            raise ValueError("Expected a byte and none/parity/framing")
        self.bench.command("uart_frame", value=value, error=error)

    def spi_frame(self, *, data, clock_bits=None):
        if not isinstance(data, bytes) or not 1 <= len(data) <= 4:
            raise ValueError("Expected 1..4 bytes")
        if clock_bits is None:
            clock_bits = 8 * len(data)
        if type(clock_bits) is not int or not 1 <= clock_bits <= 8 * len(data):
            raise ValueError("Invalid SPI clock count")
        self.bench.command("spi_frame", hexdata=data.hex(), clock_bits=clock_bits)

    def i2c_reply(self, *, register, data):
        if self.offline:
            raise RigError("I2C target disconnected")
        if (
            type(register) is not int
            or not 0 <= register < 256
            or not isinstance(data, bytes)
            or not 1 <= len(data) <= 256 - register
        ):
            raise ValueError("Invalid I2C register range")
        self.bench.command("i2c_reply", reg=register, hexdata=data.hex())

    @contextmanager
    def i2c_address_nack(self):
        if self.offline:
            raise RigError("Already disconnected")
        self.bench.command("i2c_online", enabled=False)
        self.offline = True
        try:
            yield
        finally:
            self.bench.command("i2c_online", enabled=True)
            self.offline = False
