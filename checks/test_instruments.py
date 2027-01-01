"""Host contract tests with no VISA, USB or WaveForms runtime required."""

import json
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, Mock, call, create_autospec

import numpy as np
import pytest
from pydwf import DwfState
from pydwf.core.api.analog_in import AnalogIn
from pydwf.core.api.analog_out import AnalogOut
from pydwf.core.api.digital_in import DigitalIn
from pydwf.core.api.protocol_spi import ProtocolSPI
from pydwf.core.api.protocol_uart import ProtocolUART

from mtb.bench import RigError
from mtb.sim_pico import SimPico
from mtb import Driver, Wave, connect
from mtb.ad3 import Discovery
from mtb.bridge import pico
from mtb.rigol import DHO, DP832

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name", ["ad3", "ad3_pico", "mixed", "pico", "power", "sim"])
def test_wrong_mode_rejected_before_io(name):
    config = json.loads((ROOT / "profiles" / f"{name}.json").read_text())
    with (
        pytest.raises(RigError, match="hardware"),
        connect(config, hardware=name == "sim"),
    ):
        pytest.fail("opened in wrong mode")


def test_add_scope_without_modifying_framework():
    calls = []

    class VendorScope:
        def capture(self):
            return Wave([0, 1, 0], 100)

    @contextmanager
    def vendor(log, *, channel):
        calls.append(channel)
        try:
            yield {"scope": VendorScope()}
        finally:
            calls.append("close")

    profile = {
        "devices": {"desk": {"driver": "vendor", "channel": 2}},
        "roles": {"scope": "desk"},
    }
    with connect(profile, drivers={"vendor": Driver(vendor, False)}) as lab:
        assert lab.scope.capture().samples[1] == 1
        with pytest.raises(RigError, match="missing"):
            lab.role("power")
    assert calls == [2, "close"]


def test_partial_setup_releases_devices_in_reverse():
    closed = []

    @contextmanager
    def op(log, *, name):
        try:
            yield {"uart": Mock(query=lambda command: "OK")}
        finally:
            closed.append(name)

    config = {
        "devices": {x: {"driver": "ext", "name": x} for x in ("first", "second")},
        "roles": {"uart": "first", "power": "second"},
    }
    with (
        pytest.raises(RigError, match="cannot supply"),
        connect(config, drivers={"ext": Driver(op, False)}),
    ):
        pytest.fail()
    assert closed == ["second", "first"]


@pytest.fixture
def device():
    dev = MagicMock()
    for attr, cls in [
        ("analogIn", AnalogIn),
        ("analogOut", AnalogOut),
        ("digitalIn", DigitalIn),
    ]:
        setattr(dev, attr, create_autospec(cls, instance=True, spec_set=True))
    dev.protocol.uart = create_autospec(ProtocolUART, instance=True, spec_set=True)
    dev.protocol.spi = create_autospec(ProtocolSPI, instance=True, spec_set=True)
    for engine in (dev.analogIn, dev.digitalIn):
        engine.bufferSizeGet.return_value = 4096
        engine.statusSamplesValid.return_value = 4096
        engine.status.return_value = DwfState.Done
    dev.digitalIn.internalClockInfo.return_value = 125e6
    dev.digitalIn.dividerGet.return_value = 62
    return dev


def test_ad3_shared_handle_and_cleanup(device, monkeypatch):
    lib = MagicMock()
    lib.deviceEnum.enumerateDevices.return_value = 1
    lib.deviceEnum.serialNumber.return_value = "SN"
    lib.deviceEnum.deviceName.return_value = "Analog Discovery 3"
    lib.deviceControl.open.return_value.__enter__.return_value = device
    monkeypatch.setattr("mtb.ad3.dwf.DwfLibrary", lambda: lib)
    profile = {
        "devices": {"x": {"driver": "ad3", "serial": "SN"}},
        "roles": {"awg": "x", "scope": "x"},
    }
    with (
        pytest.raises(RuntimeError, match="injected"),
        connect(profile, hardware=True) as lab,
    ):
        with lab.awg.square(frequency_hz=1000, duty_percent=25, low_v=0, high_v=3):
            assert lab.awg is lab.scope
            raise RuntimeError("injected")
    lib.deviceControl.open.assert_called_once_with(0)
    device.analogOut.configure.assert_has_calls([call(0, 1), call(0, 0)])
    lib.deviceControl.open.return_value.__exit__.assert_called_once()


def test_ad3_voltage_and_rate(device):
    adc = device.analogIn
    adc.frequencyGet.return_value = 1_999_999
    adc.statusData.return_value = np.ones(4096)
    with Discovery(device).dc(voltage_v=1.65):
        trace = Discovery(device, channel=2).capture()
    assert trace.rate_hz == 1_999_999
    adc.statusData.assert_called_once_with(1, 4096)
    assert not trace.samples.flags.writeable


def test_ad3_arm_stimulus_read_order(device):
    events = []
    states = iter([DwfState.Prefill, DwfState.Armed, DwfState.Done])
    logic = device.digitalIn

    def status(read):
        state = next(states)
        events.append(state)
        return state

    logic.status.side_effect = status
    logic.statusData.return_value = np.array([0, 2] * 2048)
    wave = Discovery(device).capture_bit(
        line=1, on_armed=lambda: events.append("pulse")
    )
    assert events == [DwfState.Prefill, DwfState.Armed, "pulse", DwfState.Done]
    assert wave.rising_edges == 2048
    assert wave.rate_hz == 125e6 / 62
    logic.triggerSet.assert_called_once_with(0, 0, 2, 0)


def test_ad3_premature_trigger_does_not_send(device):
    with pytest.raises(RigError, match="Premature"):
        Discovery(device).capture_bit(line=0, on_armed=lambda: pytest.fail())
    device.digitalIn.configure.assert_called_with(False, False)


def test_ad3_timeout_stops_capture(device, monkeypatch):
    device.digitalIn.status.return_value = DwfState.Armed
    monkeypatch.setattr("mtb.ad3.time", Mock(monotonic=Mock(side_effect=[0, 6])))
    with pytest.raises(RigError, match="timeout"):
        Discovery(device).capture_bit(line=0)
    device.digitalIn.configure.assert_called_with(False, False)


def test_ad3_protocols(device):
    io = Discovery(device)
    uart = device.protocol.uart
    uart.rx.side_effect = [(b"", 0), (b"PO", 0), (b"NG\r\n", 0)]
    assert io.query("PING") == "PONG"
    uart.tx.assert_called_once_with(b"PING\n")
    spi = device.protocol.spi
    spi.writeRead.return_value = [255, 85]
    assert io.transfer(b"\xff\x55") == b"\xff\x55"
    spi.select.assert_has_calls([call(2, 1), call(2, 0), call(2, 1)])


def test_pico_releases_on_failure(monkeypatch):
    link = Mock(wraps=SimPico())
    monkeypatch.setattr("mtb.bridge.UsbLink", lambda port: link)
    with (
        pytest.raises(ValueError),
        pico(lambda e: None, port="test", uid="sim-a") as roles,
    ):
        assert roles["uart"].query("PING") == "PONG"
        roles["pulses"].send(frequency_hz=16000, count=16)
        assert roles["uart"].query("COUNT?") == "16"
        raise ValueError
    assert link.call.call_args == call("release")
    link.close.assert_called_once()


def test_dp832_turns_off_on_failure():
    dev = Mock()
    dev.query.side_effect = ["OFF", "CH1:30V/3A,3.300,0.1000", "ON", "3.29", "OFF"]
    ps = DP832(dev, 1, 3.3, 0.1)
    with pytest.raises(AssertionError):
        with ps.supply(voltage_v=3.3, current_limit_a=0.1):
            assert ps.measure_voltage_v() == 3.29
            raise AssertionError
    assert dev.write.call_args_list == [
        call(":APPL CH1,3.3,0.1"),
        call(":OUTP CH1,ON"),
        call(":OUTP CH1,OFF"),
    ]


def test_dp832_rejects_stale_setpoint():
    dev = Mock()
    dev.query.side_effect = ["OFF", "CH1:30V/3A,5.000,0.1000", "OFF"]
    with (
        pytest.raises(RigError, match="settings"),
        DP832(dev, 1, 3.3, 0.1).supply(voltage_v=3.3, current_limit_a=0.1),
    ):
        pytest.fail()
    assert call(":OUTP CH1,ON") not in dev.write.call_args_list


@pytest.mark.parametrize("bad", [3.31, float("inf"), float("nan"), -1, True])
def test_invalid_output_never_reaches_driver(bad):
    dev = Mock()
    with (
        pytest.raises(ValueError),
        DP832(dev, 1, 3.3, 0.1).supply(voltage_v=bad, current_limit_a=0.1),
    ):
        pytest.fail()
    with pytest.raises(ValueError), Discovery(dev).dc(voltage_v=bad):
        pytest.fail()
    assert not dev.mock_calls


def test_dho_binary_conversion():
    dev = Mock()
    dev.query.side_effect = ["1", "WAIT", "STOP", "CHAN1", "0,0,3,1,1e-6,0,0,0.1,1,128"]
    dev.query_binary_values.return_value = np.array([119, 129, 139], dtype=np.uint8)
    wave = DHO(dev, 1).capture()
    np.testing.assert_allclose(wave.samples, [-1, 0, 1])
    assert wave.rate_hz == 1e6
    writes = [c.args[0] for c in dev.write.call_args_list]
    assert writes[:3] == [":RUN", ":SING", ":STOP"]


def test_dho_never_returns_previous_waveform(monkeypatch):
    dev = Mock()
    dev.query.side_effect = lambda q: "1" if "DISP" in q else "STOP"
    clock = iter(range(100))
    monkeypatch.setattr("mtb.rigol.time.monotonic", lambda: next(clock))
    monkeypatch.setattr("mtb.rigol.time.sleep", lambda s: None)
    with pytest.raises(RigError, match="did not start"):
        DHO(dev, 1).capture()
    assert [c.args[0] for c in dev.write.call_args_list] == [":RUN", ":STOP"]
    dev.query_binary_values.assert_not_called()


def test_pwm_partial_ends_and_evidence(tmp_path):
    wave = Wave(np.tile([3] * 5 + [0] * 15, 10)[3:-2], 20_000)
    pwm = wave.pwm(threshold=1.5)
    assert (pwm.frequency_hz, pwm.duty_percent, pwm.cycles) == (1000, 25, 8)
    wave.save(tmp_path, "trace")
    np.testing.assert_array_equal(
        np.loadtxt(tmp_path / "trace.csv", delimiter=",", skiprows=1)[:, 1],
        wave.samples,
    )
    assert (tmp_path / "trace.png").read_bytes().startswith(b"\x89PNG")


@pytest.mark.parametrize("samples", [[0, 0, 0], [0, 1] * 20, [0, float("nan")]])
def test_bad_wave_is_not_a_pass(samples):
    with pytest.raises(RigError):
        Wave(samples, 1e6).pwm(threshold=0.5)


def test_templates_never_open_real_device(monkeypatch):
    monkeypatch.setattr(
        "mtb.ad3.dwf.DwfLibrary", lambda: pytest.fail("hardware access")
    )
    config = json.loads((ROOT / "profiles" / "ad3.json").read_text())
    with pytest.raises(RigError, match="Replace"), connect(config, hardware=True):
        pytest.fail()


def test_idn_mismatch_never_writes(monkeypatch):
    dev = Mock()
    dev.query.return_value = "RIGOL TECHNOLOGIES,DP832,UNEXPECTED,1.0"
    rm = Mock()
    rm.open_resource.return_value = dev
    monkeypatch.setattr("pyvisa.ResourceManager", lambda backend: rm)
    profile = {
        "devices": {
            "x": {
                "driver": "rigol_dp832",
                "resource": "mock",
                "serial": "SN",
                "channel": 1,
                "max_v": 3.3,
                "max_a": 0.1,
            }
        },
        "roles": {"power": "x"},
    }
    with (
        pytest.raises(RigError, match="Unexpected VISA"),
        connect(profile, hardware=True),
    ):
        pytest.fail()
    dev.write.assert_not_called()
    dev.close.assert_called_once()
    rm.close.assert_called_once()


@pytest.mark.parametrize("suffix", ["::INSTR", "::0::INSTR"])
def test_usb_default_selects_serial(monkeypatch, suffix):
    rm = Mock()
    target = "USB0::0x1AB1::0x1234::SN" + suffix
    rm.list_resources.return_value = ("USB0::1::2::SN2::INSTR", target)
    dev = rm.open_resource.return_value
    dev.query.return_value = "RIGOL TECHNOLOGIES,DHO814,SN,1.0"
    monkeypatch.setattr("pyvisa.ResourceManager", lambda backend: rm)
    profile = {
        "devices": {"x": {"driver": "rigol_dho", "serial": "SN"}},
        "roles": {"scope": "x"},
    }
    with connect(profile, hardware=True):
        rm.list_resources.assert_called_once_with("USB?*::INSTR")
        rm.open_resource.assert_called_once_with(target)
        dev.query.assert_called_once_with("*IDN?")


@pytest.mark.parametrize("count", [0, 2])
def test_usb_no_guessing(monkeypatch, count):
    rm = Mock()
    rm.list_resources.return_value = [f"USB{i}::1::2::SN::INSTR" for i in range(count)]
    monkeypatch.setattr("pyvisa.ResourceManager", lambda backend: rm)
    profile = json.loads((ROOT / "profiles/power.json").read_text())
    profile["devices"]["supply"]["serial"] = "SN"
    with pytest.raises(RigError, match="one USB VISA"), connect(profile, hardware=True):
        pytest.fail()
    rm.open_resource.assert_not_called()
    rm.close.assert_called_once()


def test_ad3_simultaneous_digital_lines(device):
    logic = device.digitalIn
    logic.internalClockInfo.return_value = 100_000_000
    logic.dividerGet.return_value = 50
    logic.statusData.return_value = np.array([0, 1, 2, 3] * 1024)
    a, b = Discovery(device).capture_lines([0, 1])
    logic.statusData.assert_called_once_with(4096, 16)
    assert list(a.samples[:4]) == [0, 1, 0, 1]
    assert list(b.samples[:4]) == [0, 0, 1, 1]
