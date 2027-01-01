"""ALIENTEK DP100 USB HID. One dedicated preset, firmware protocol 0x10/30/35."""

import struct
from contextlib import contextmanager
from decimal import Decimal

from .bench import RigError
from .sources import Supply, integer

VID, PID = 0x2E3C, 0xAF01
_SETTINGS = struct.Struct("<BBHHHH")


def crc16(data):
    """Modbus CRC, low byte first."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc.to_bytes(2, "little")


def exchange(dev, command, payload=b"", *, size):
    body = bytes([0xFB, command, 0, len(payload)]) + payload
    # hidapi wants an extra zero report ID for unnumbered reports.
    packet = b"\x00" + (body + crc16(body)).ljust(64, b"\x00")
    if dev.write(packet) != len(packet):
        raise RigError("DP100 incomplete HID write")
    raw = bytes(dev.read(64, 1000))
    if len(raw) != 64 or raw[:4] != bytes([0xFA, command, 0, size]):
        raise RigError(
            f"DP100 timeout or invalid reply for 0x{command:02x}: {raw[:4].hex()}"
        )
    end = 4 + size
    if raw[end : end + 2] != crc16(raw[:end]):
        raise RigError("DP100 bad reply CRC")
    return raw[4:end]


@contextmanager
def device():
    import hid

    candidates = hid.enumerate(VID, PID)
    if len(candidates) != 1:
        raise RigError(
            f"Connect exactly one DP100 in USBD mode, found {len(candidates)}"
        )
    dev = hid.device()
    dev.open_path(candidates[0]["path"])
    try:
        info = exchange(dev, 0x10, size=40)
        model = info[:16].split(b"\0", 1)[0].strip().decode("ascii")
        if model not in {"ATP-DP100", "ATK-DP100", "DP100", "ATK-MDP100"}:
            raise RigError(f"Unexpected DP100 model: {model!r}")
        yield (
            dev,
            dict(
                model=model,
                serial=info[32:36].hex().upper(),
                firmware=int.from_bytes(info[18:20], "little"),
            ),
        )
    finally:
        dev.close()


def read_settings(dev):
    values = _SETTINGS.unpack(exchange(dev, 0x35, b"\x80", size=10))
    if values[0] > 9 or values[1] > 1:
        raise RigError("Unexpected DP100 preset or output state")
    return values


def identify():
    with device() as (dev, identity):
        preset, on, mv, ma, ovp, ocp = read_settings(dev)
        return dict(
            **identity,
            preset=preset,
            output=bool(on),
            mV=mv,
            mA=ma,
            ovp_mV=ovp,
            ocp_mA=ocp,
        )


def milli(value, step):
    scaled = Decimal(str(value)) * 1000
    if scaled % step:
        raise ValueError(f"DP100 requires increments of {step}/1000")
    return int(scaled)


class DP100(Supply):
    def __init__(self, dev, log, preset, max_v, max_a):
        super().__init__(max_v, max_a)
        self.dev, self.log, self.preset = dev, log, integer(preset, 0, 9)
        self.pending = None
        self.check_idle()

    def check_idle(self):
        values = read_settings(self.dev)
        if values[:2] != (self.preset, 0):
            raise RigError("Select the configured DP100 preset and switch output OFF")
        return values

    def apply(self, mode, values):
        index, on, *settings = values
        payload = _SETTINGS.pack(mode | index, on, *settings)
        if exchange(self.dev, 0x35, payload, size=1) != b"\x01":
            raise RigError("DP100 command rejected")
        if read_settings(self.dev) != values:
            raise RigError("DP100 output state or settings mismatch")
        self.log(
            dict(
                device="dp100",
                preset=index,
                output=bool(on),
                mV=settings[0],
                mA=settings[1],
            )
        )

    def start(self, v, a):
        mv, ma = milli(v, 10), milli(a, 1)
        before = self.check_idle()
        ovp, ocp = before[4:]
        if (ovp and mv > ovp) or (ocp and ma > ocp):
            raise RigError("DP100 requested value exceeds preset protection")
        off = (self.preset, 0, mv, ma, ovp, ocp)
        if before != off:
            self.apply(0x40, off)
        # A lost ON acknowledgement may still mean the output is live.
        self.pending = off
        self.apply(0x20, (self.preset, 1, *off[2:]))

    def stop(self):
        if self.pending is None:
            return
        try:
            self.apply(0x20, self.pending)
        except Exception as exc:
            raise RigError("DP100 OFF unconfirmed. Switch OFF manually now!") from exc
        self.pending = None

    def measure_voltage_v(self):
        return self.read_output()[0]

    def measure_current_a(self):
        return self.read_output()[1]

    def read_output(self):
        data = exchange(self.dev, 0x30, size=16)
        mv, ma = struct.unpack_from("<HH", data, 2)
        if mv > 40000 or ma > 6000:
            raise RigError("Unexpected DP100 readings")
        self.log(dict(device="dp100", measured_mV=mv, measured_mA=ma))
        return mv / 1000, ma / 1000


@contextmanager
def dp100(log, *, serial, preset, max_v, max_a):
    with device() as (dev, identity):
        if not serial or identity["serial"] != serial.upper():
            raise RigError("DP100 serial mismatch")
        log(identity)
        supply = DP100(dev, log, preset, max_v, max_a)
        try:
            yield {"power": supply}
        finally:
            supply.stop()
