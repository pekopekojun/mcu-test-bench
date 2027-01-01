"""Saleae digital v0 fixtures. No hardware or running Logic 2 required."""

import json
import struct
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from mtb.bench import RigError
from mtb import connect
from mtb.logic8 import decode

RATE = 50_000_000


def binary(ticks, initial=0, end=0.15):
    return struct.pack(
        "<8siiIddQ", b"<SALEAE>", 0, 0, initial, 0.0, end, len(ticks)
    ) + struct.pack(f"<{len(ticks)}d", *(i / RATE for i in ticks))


@pytest.fixture
def rig(monkeypatch):
    try:
        from saleae import automation as api
    except ImportError:
        api = MagicMock()
        monkeypatch.setitem(sys.modules, "saleae", SimpleNamespace(automation=api))
    manager = MagicMock()
    link = MagicMock()
    link.__enter__.return_value = manager
    monkeypatch.setattr(api.Manager, "connect", MagicMock(return_value=link))
    manager.get_devices.return_value = [
        SimpleNamespace(
            device_id="abc", is_simulation=False, device_type=api.DeviceType.LOGIC_8
        )
    ]
    capture = manager.start_capture.return_value
    capture.__enter__.return_value = capture
    monkeypatch.setattr("mtb.logic8.time.sleep", lambda _: None)
    profile = {
        "devices": {"desk": {"driver": "logic8", "device_id": "abc"}},
        "roles": {"logic": "desk"},
    }
    return profile, manager, capture


@pytest.mark.parametrize("burst", [False, True])
def test_existing_logic_cases(rig, burst):
    profile, manager, capture = rig
    order = []

    def export(folder, *, digital_channels):
        order.append("export")
        assert digital_channels == [int(burst)]
        period = 3125 if burst else 5000
        base = 2_500_000 if burst else 100
        ticks = [
            base + i * period + j
            for i in range(16 if burst else 25)
            for j in (0, period // 2)
        ]
        Path(folder, "digital.bin").write_bytes(binary(ticks))

    capture.export_raw_data_binary.side_effect = export
    capture.stop.side_effect = lambda: order.append("stop")

    def stimulate():
        manager.start_capture.assert_called_once()
        order.append("stimulate")

    with connect(profile, hardware=True) as lab:
        wave = lab.logic.capture_bit(
            line=int(burst), on_armed=stimulate if burst else None
        )
    assert order == (["stimulate"] if burst else []) + ["stop", "export"]
    assert wave.rising_edges == (16 if burst else 20)
    assert wave.pwm(threshold=0.5).frequency_hz == pytest.approx(
        16000 if burst else 10000
    )
    capture.__exit__.assert_called_once()


def test_channel_and_cleanup(rig):
    profile, manager, capture = rig
    with connect(profile, hardware=True) as lab:
        with pytest.raises(ValueError):
            lab.logic.capture_bit(line=8)
        manager.start_capture.assert_not_called()

        def fail():
            raise RuntimeError("stimulus failed")

        with pytest.raises(RuntimeError, match="stimulus failed"):
            lab.logic.capture_bit(line=1, on_armed=fail)
    capture.stop.assert_called_once()
    capture.__exit__.assert_called_once()
    capture.export_raw_data_binary.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [("device_id", "wrong"), ("is_simulation", True), ("device_type", None)],
)
def test_device_identity(rig, field, value):
    profile, manager, _ = rig
    setattr(manager.get_devices.return_value[0], field, value)
    with pytest.raises(RigError), connect(profile, hardware=True):
        pytest.fail("Wrong device accepted")


@pytest.mark.parametrize(
    "data",
    [
        b"",
        binary([1])[:-1],
        binary([10, 5]),
        binary([], initial=1),
        binary([10, 5000]),
        binary([100], end=0.000003),
        binary([1]).replace(b"<SALEAE>", b"BADMAGIC"),
    ],
)
def test_bad_or_truncated_burst(tmp_path, data):
    path = tmp_path / "digital.bin"
    path.write_bytes(data)
    with pytest.raises(RigError):
        decode(path, RATE, 4096, True)


@pytest.mark.parametrize("name", ["logic8_ad3", "logic8_pico"])
def test_profile_guard(name):
    profile = json.loads(
        (Path(__file__).resolve().parents[1] / "profiles" / f"{name}.json").read_text()
    )
    with (
        pytest.raises(RigError, match="Replace example"),
        connect(profile, hardware=True),
    ):
        pytest.fail("Placeholder accepted")


def test_two_channels_one_capture(rig):
    profile, manager, capture = rig

    def export(folder, *, digital_channels):
        line = digital_channels[0]
        Path(folder, "digital.bin").write_bytes(binary([100 + line, 200 + line]))

    capture.export_raw_data_binary.side_effect = export
    with connect(profile, hardware=True, signals={"a": 0, "b": 1}) as lab:
        trace = lab.logic.capture(signals=["a", "b"])
        assert trace.delays_ns("a", "b")[0] == 20
    manager.start_capture.assert_called_once()
    capture.stop.assert_called_once()
