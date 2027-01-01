"""Emulated HID reports. No physical power output."""

import json
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from mtb.bench import RigError
from mtb import connect
from mtb.dp100 import crc16, identify


class Fake:
    def __init__(self):
        self.settings = (9, 0, 1200, 50, 4000, 200)
        self.changes = []
        self.closed = False
        self.fail = None

    def open_path(self, path):
        assert path == b"dp100"

    def close(self):
        self.closed = True

    def write(self, packet):
        assert len(packet) == 65 and packet[:2] == b"\x00\xfb"
        command = packet[2]
        n = packet[4]
        assert crc16(packet[1 : n + 5]) == packet[n + 5 : n + 7]
        payload = packet[5 : n + 5]
        if command == 0x10:
            data = b"ATK-DP100".ljust(32, b"\0") + bytes.fromhex("12345678") + bytes(4)
        elif command == 0x30:
            data = struct.pack("<HHH", 12000, 3301, 12) + bytes(10)
        elif command == 0x35 and payload == b"\x80":
            data = struct.pack("<BBHHHH", *self.settings)
        else:
            assert command == 0x35
            mode, on, *settings = struct.unpack("<BBHHHH", payload)
            assert mode in (0x49, 0x29)
            assert settings[-2:] == [4000, 200]
            self.changes.append((mode, on))
            if self.fail != "ignore":
                self.settings = (mode & 15, on, *settings)
            if (self.fail == "timeout" and on) or (
                self.fail == "off" and mode == 0x29 and not on
            ):
                self.reply = b""
                return 65
            data = b"\x01"
        reply = bytes([0xFA, command, 0, len(data)]) + data
        self.reply = (
            reply + (b"\x11\x11" if self.fail == "crc" else crc16(reply))
        ).ljust(64, b"\0")
        return 65

    def read(self, size, timeout):
        assert (size, timeout) == (64, 1000)
        return self.reply


@pytest.fixture
def rig(monkeypatch):
    dev = Fake()
    module = SimpleNamespace(
        enumerate=lambda v, p: [dict(path=b"dp100")], device=lambda: dev
    )
    monkeypatch.setitem(sys.modules, "hid", module)
    profile = json.loads(
        (Path(__file__).parents[1] / "profiles/dp100.json").read_text()
    )
    profile["devices"]["supply"]["serial"] = "12345678"
    return profile, dev


def test_wire_vectors():
    for request, crc in [
        ("fb100000", "30c5"),
        ("fb300000", "310f"),
        ("fb35000180", "ce28"),
    ]:
        assert crc16(bytes.fromhex(request)).hex() == crc


def test_identify_no_changes(rig):
    _, dev = rig
    assert identify()["serial"] == "12345678"
    assert dev.closed and not dev.changes


def test_supply(rig):
    profile, dev = rig
    with connect(profile, hardware=True) as lab:
        with lab.power.supply(voltage_v=3.3, current_limit_a=0.1):
            assert dev.settings == (9, 1, 3300, 100, 4000, 200)
            assert lab.power.measure_voltage_v() == 3.301
            assert lab.power.measure_current_a() == 0.012
    assert dev.changes == [(0x49, 0), (0x29, 1), (0x29, 0)]
    assert dev.closed and dev.settings[1] == 0


@pytest.mark.parametrize(
    "fault",
    [
        "serial",
        "preset",
        "on",
        "crc",
        "ignore",
        "timeout",
        "off",
        "limit",
        "step",
        "body",
    ],
)
def test_failed_transaction(rig, fault):
    profile, dev = rig
    dev.fail = fault
    if fault == "serial":
        profile["devices"]["supply"]["serial"] = "wrong"
    if fault == "preset":
        profile["devices"]["supply"]["preset"] = 1
    if fault == "on":
        dev.settings = (9, 1, *dev.settings[2:])
    volts = {"limit": 3.4, "step": 3.299}.get(fault, 3.3)
    with pytest.raises((RigError, ValueError, RuntimeError)) as err:
        with connect(profile, hardware=True) as lab:
            with lab.power.supply(voltage_v=volts, current_limit_a=0.1):
                if fault == "body":
                    raise RuntimeError("test failed")
    if fault in ("timeout", "body", "off"):
        assert dev.changes[-1] == (0x29, 0)
    elif fault == "ignore":
        assert dev.changes == [(0x49, 0)]
    else:
        assert not dev.changes
    if fault == "off":
        assert "OFF unconfirmed" in str(err.value)
    assert dev.closed
