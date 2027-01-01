"""Tests of the host logic only, no serial or VISA hardware."""

from unittest.mock import Mock
import pytest
from mtb.bench import Bench, RigError
from mtb.sim_pico import SimPico


@pytest.mark.parametrize(
    "count,hz", [(0, 1000), (17, 1000), (10, 999), (1, 20001), (1.1, 1500)]
)
def test_invalid_requests_never_sent(count, hz):
    io = SimPico()
    b = Bench(io, lambda ev: None)
    with pytest.raises(ValueError):
        b.send(count=count, frequency_hz=hz)
    assert io.edges == 0


@pytest.mark.parametrize("count", range(1, 17))
def test_feedback_width(count):
    b = Bench(SimPico(), lambda ev: None)
    assert b.send(frequency_hz=1000, count=count) == (0xAAAAAAAA >> (2 * (16 - count)))


def test_usb_framing(monkeypatch):
    import json
    import serial
    from mtb.bench import UsbLink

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
    from mtb.bench import UsbLink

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
