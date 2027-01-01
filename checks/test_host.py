"""Tests of the host logic only, no serial or VISA hardware."""

from unittest.mock import Mock
import pytest
from bench import Bench, Dut, RigError, SimLink
from scope_dho import read_scope


@pytest.mark.parametrize(
    "count,hz", [(0, 1000), (17, 1000), (10, 999), (1, 20001), (1.1, 1500)]
)
def test_invalid_requests_never_sent(count, hz):
    io = SimLink("a", "none")
    b = Bench(io, lambda ev: None)
    with pytest.raises(ValueError):
        b.pulse(count=count, hz=hz)
    assert io.edges == 0


@pytest.mark.parametrize("count", range(1, 17))
def test_feedback_width(count):
    b = Bench(SimLink("a", "none"), lambda ev: None)
    assert b.pulse(hz=1000, count=count) == (0xAAAAAAAA >> (2 * (16 - count)))


def test_bench_vs_dut():
    b = Bench(SimLink("b", "open-wire"), lambda ev: None)
    with pytest.raises(RigError, match="GP11"):
        b.pulse(count=8, hz=1000)
    b = Bench(SimLink("a", "lost-edge"), lambda ev: None)
    b.pulse(count=8, hz=1000)
    assert Dut(b, "a").count() == 7


def test_scope():
    mock = Mock()
    mock.query.side_effect = ["RIGOL,DHO914,EXAMPLE,FW\n", "1.6E+04", "2.5E1"]
    assert read_scope(mock, 2)["frequency_hz"] == 16000
    assert [c.args[0] for c in mock.query.call_args_list] == [
        "*IDN?",
        ":MEASure:ITEM? FREQuency,CHANnel2",
        ":MEASure:ITEM? PDUTy,CHANnel2",
    ]


@pytest.mark.parametrize(
    "bad_id,hz",
    [("OTHER,XYZ", "1"), ("RIGOL,DHO814", "9.9E37"), ("RIGOL,DHO814", "nan")],
)
def test_scope_rejects_invalid(bad_id, hz):
    mock = Mock()
    mock.query.side_effect = [bad_id, hz, "50"]
    with pytest.raises((ValueError, RuntimeError)):
        read_scope(mock, 1)


def test_usb_framing(monkeypatch):
    import json
    import serial
    from bench import UsbLink

    serial_io = Mock()
    monkeypatch.setattr(serial, "Serial", lambda *a, **k: serial_io)
    link = UsbLink("mock")
    seq = link.seq + 1
    serial_io.read_until.side_effect = [
        b"banner\r\n",
        b'@{"seq":',
        str(seq).encode() + b',"value":"PONG"}\r\n',
        b'@{"seq":0,"value":"old"}\n',
    ]
    assert link.call("line", text="PING") == "PONG"
    frame = serial_io.write.call_args.args[0]
    assert frame.startswith(b"@") and frame.endswith(b"\n")
    assert json.loads(frame[1:]) == {"seq": seq, "op": "line", "args": {"text": "PING"}}
    with pytest.raises(RigError, match="sequence"):
        link.call("hello")
    link.close()


def test_late_reply_is_discarded(monkeypatch):
    import serial
    from bench import UsbLink

    serial_io = Mock()
    monkeypatch.setattr(serial, "Serial", lambda *a, **k: serial_io)
    link = UsbLink("mock")
    link.seq += 1  # this call timed out on the host
    late = link.seq
    serial_io.read_until.side_effect = [
        b'@{"seq":%d,"error":"late"}\n' % late,
        b'@{"seq":%d,"value":true}\n' % (late + 1),
    ]
    assert link.call("release") is True
