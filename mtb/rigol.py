"""RIGOL DHO800/900 and DP832(A). Require an exact instrument serial."""

import math
import time
from contextlib import closing, contextmanager

import numpy as np

from .bench import RigError

from .sources import Supply, integer
from .wave import Wave


def usb_resources(rm):
    return rm.list_resources("USB?*::INSTR")


def resolve_resource(rm, resource, serial):
    if resource != "USB":
        return resource
    matches = []
    for address in usb_resources(rm):
        parts = address.split("::")
        if len(parts) in (5, 6) and serial and parts[3] == serial:
            matches.append(address)
    if len(matches) != 1:
        raise RigError(
            f"Expected one USB VISA instrument for {serial!r}, found {len(matches)}. "
            "Run python -m mtb.identify --visa and check the USB resource."
        )
    return matches[0]


@contextmanager
def visa(log, resource, serial, backend, models):
    import pyvisa

    with (
        closing(pyvisa.ResourceManager(backend)) as rm,
        closing(rm.open_resource(resolve_resource(rm, resource, serial))) as dev,
    ):
        dev.timeout = 3000
        dev.write_termination = dev.read_termination = "\n"
        ident = dev.query("*IDN?").strip()
        fields = [s.strip() for s in ident.split(",")]
        if (
            len(fields) < 3
            or "RIGOL" not in fields[0].upper()
            or fields[1].upper() not in models
            or not serial
            or fields[2] != serial
        ):
            raise RigError(f"Unexpected VISA device: {ident}")
        log(dict(idn=ident))
        yield dev


class DHO:
    def __init__(self, dev, channel):
        self.dev = dev
        self.channel = integer(channel, 1, 4)

    def read_current(self):
        """Read front-panel measurements without arming a new acquisition."""

        def read(item):
            raw = self.dev.query(f":MEASure:ITEM? {item},CHANnel{self.channel}")
            try:
                value = float(raw)
            except ValueError as exc:
                raise RigError(f"Invalid DHO {item}: {raw!r}") from exc
            if not math.isfinite(value) or abs(value) >= 1e30:
                raise RigError(f"Invalid DHO {item}: {raw!r}")
            return value

        frequency = read("FREQuency")
        duty = read("PDUTy")
        if frequency <= 0 or not 0 <= duty <= 100:
            raise RigError(f"Invalid DHO readings: {frequency}, {duty}")
        return frequency, duty

    def _wait(self, ready, message):
        deadline = time.monotonic() + 5
        while not ready(self.dev.query(":TRIG:STAT?").strip().upper()):
            if time.monotonic() > deadline:
                raise RigError(message)
            time.sleep(0.02)

    def capture(self):
        """Single acquisition. Range, probe ratio, time base and trigger set on instrument."""
        dev = self.dev
        ch = f"CHAN{self.channel}"
        if dev.query(f":{ch}:DISP?").strip().upper() not in {"1", "ON"}:
            raise RigError(f"Enable {ch} first")
        try:
            # A STOP left over from the previous capture must not look like a new one.
            # See the scope running first, then any later STOP belongs to this call.
            dev.write(":RUN")
            self._wait(lambda state: state != "STOP", "DHO did not start running")
            dev.write(":SING")
            self._wait(lambda state: state == "STOP", "DHO trigger timeout")
        finally:
            dev.write(":STOP")
        dev.write(f":WAV:SOUR {ch}")
        dev.write(":WAV:MODE NORM")
        dev.write(":WAV:FORM BYTE")
        if dev.query(":WAV:SOUR?").strip().upper().replace("CHANNEL", "CHAN") != ch:
            raise RigError("Unexpected waveform source")
        dev.write(":WAV:STAR 1")
        fmt, mode, n, _, dx, _, _, dy, origin, ref = map(
            float, dev.query(":WAV:PRE?").strip().split(",")
        )
        if fmt != 0 or mode != 0 or not 2 <= n <= 1e6 or not dx > 0 or not dy > 0:
            raise RigError("Invalid DHO preamble")
        dev.write(f":WAV:STOP {int(n)}")
        raw = dev.query_binary_values(":WAV:DATA?", datatype="B", container=np.array)
        if len(raw) != n:
            raise RigError("Incomplete DHO waveform")
        return Wave((raw.astype(float) - origin - ref) * dy, 1 / dx)


@contextmanager
def dho(log, *, resource="USB", serial, channel=1, backend=""):
    models = {
        "DHO802",
        "DHO804",
        "DHO812",
        "DHO814",
        "DHO914",
        "DHO924",
        "DHO914S",
        "DHO924S",
    }
    with visa(log, resource, serial, backend, models) as dev:
        yield {"scope": DHO(dev, channel)}


class DP832(Supply):
    def __init__(self, dev, channel, max_v, max_a):
        super().__init__(max_v, max_a)
        self.dev = dev
        self.ch = f"CH{integer(channel, 1, 3)}"

    def state(self):
        value = self.dev.query(f":OUTP? {self.ch}").strip().upper()
        if value not in ("1", "ON", "0", "OFF"):
            raise RigError("Unknown output state")
        return value in ("1", "ON")

    def start(self, v, a):
        if self.state():
            raise RigError("Output must initially be off")
        self.dev.write(f":APPL {self.ch},{v:.9g},{a:.9g}")
        fields = self.dev.query(f":APPL? {self.ch}").strip().split(",")
        if (
            len(fields) != 3
            or fields[0].split(":")[0] != self.ch
            or float(fields[1]) != v
            or float(fields[2]) != a
        ):
            raise RigError(
                "DP832 voltage/current settings did not match. Refusing output."
            )
        self.dev.write(f":OUTP {self.ch},ON")
        if not self.state():
            raise RigError("DP832 did not turn on")

    def stop(self):
        self.dev.write(f":OUTP {self.ch},OFF")
        if self.state():
            raise RigError("Check DP832 immediately: output still enabled")

    def measure_voltage_v(self):
        value = float(self.dev.query(f":MEAS? {self.ch}"))
        if not math.isfinite(value) or abs(value) > 40:
            raise RigError("Invalid voltage reading")
        return value


@contextmanager
def dp832(log, *, resource="USB", serial, channel, max_v, max_a, backend=""):
    with visa(log, resource, serial, backend, {"DP832", "DP832A"}) as dev:
        power = DP832(dev, channel, max_v, max_a)
        if power.state():
            raise RigError("Select a dedicated DP832 channel with output OFF")
        try:
            yield {"power": power}
        finally:
            if power.active:
                power.stop()
