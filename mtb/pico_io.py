"""Pico USB operations. Pin numbers are GP numbers, not header positions."""

from .bench import RigError

from .sources import bounded, integer

DIGITAL = (2, 3, 6, 7, 9, 10, 11, 12, 13, 14, 15, 20, 21, 22)
BANK = (12, 13, 14, 15)
ANALOG = (26, 27, 28)


class PicoIO:
    def __init__(self, bench, pins=None, reference_v=3.3):
        self.bench = bench
        self.pins = pins or {}
        self.reference_v = bounded(reference_v, 0.1, 3.6)

    def pin(self, name, allowed=DIGITAL):
        number = self.pins.get(name) if isinstance(name, str) else name
        if type(number) is not int or number not in allowed:
            raise ValueError(f"Unknown or unavailable Pico pin: {name}")
        return number

    def send(self, op, **args):
        if self.bench.call(op, **args) is not True:
            raise RigError(f"No acknowledgement for {op}")

    def high(self, name):
        self.send("gpio_write", pin=self.pin(name), level=1)

    def low(self, name):
        self.send("gpio_write", pin=self.pin(name), level=0)

    def hiz(self, name):
        self.send("gpio_hiz", pin=self.pin(name))

    def read(self, name):
        return integer(self.bench.call("gpio_read", pin=self.pin(name)), 0, 1)

    def pulse(self, name, *, width_us):
        self.send("pulse", pin=self.pin(name), width_us=integer(width_us, 1, 100000))

    def start(self, name, *, frequency_hz, duty):
        self.send(
            "pwm_start",
            pin=self.pin(name),
            hz=integer(frequency_hz, 100, 1000000),
            duty=integer(duty, 1, 99),
        )

    def stop(self, name):
        self.send("pwm_stop", pin=self.pin(name))

    def read_raw(self, name):
        return integer(self.bench.call("adc", pin=self.pin(name, ANALOG)), 0, 65535)

    def read_voltage(self, name):
        return self.read_raw(name) * self.reference_v / 65535

    def __call__(self):
        return Sequence(self)


class Sequence:
    def __init__(self, io):
        self.io = io
        self.steps = []
        self.mask = 0
        self.dirty = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if exc[0] is None and self.dirty:
            self.wait_us(1)

    def high(self, name):
        self.mask |= 1 << (self.io.pin(name, BANK) - 12)
        self.dirty = True

    def low(self, name):
        self.mask &= ~(1 << (self.io.pin(name, BANK) - 12))
        self.dirty = True

    def wait_us(self, duration):
        if len(self.steps) >= 1024:
            raise ValueError("At most 1024 bank states")
        self.steps.append((self.mask, integer(duration, 1, 20000)))
        self.dirty = False

    def run(self):
        if not self.steps or self.dirty:
            raise ValueError("Finish sequence before running")
        self.io.send("sequence", steps=list(self.steps))
