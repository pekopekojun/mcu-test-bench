"""Exercise actual bridge dispatch and FIFO packing with fake MicroPython peripherals."""

import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar

import pytest

from bench import Bench, RigError
from hil.faults import FaultInjector


@pytest.fixture
def rig(monkeypatch):
    class Pin:
        IN, OUT = 0, 1
        modes: ClassVar[dict] = {}

        def __init__(self, number, mode=None, pull=None, value=None):
            self.modes[number] = (mode, value)

    class Engine:
        ready = True

        def __init__(self, index, program, *, freq, **pins):
            self.index = index
            self.freq = freq
            self.words = []
            engines.append(self)

        def put(self, word):
            self.words.append(word)

        def active(self, state):
            self.running = state

        def rx_fifo(self):
            return self.ready

        def get(self):
            return 0

    engines = []
    machine = SimpleNamespace(
        Pin=Pin,
        UART=None,
        SPI=None,
        unique_id=lambda: b"mock",
        I2CTarget=lambda bus, **kw: SimpleNamespace(**kw, deinit=lambda: None),
    )
    rp2 = SimpleNamespace(
        asm_pio=lambda **kw: lambda fn: fn,
        StateMachine=Engine,
        PIO=SimpleNamespace(OUT_LOW=0, OUT_HIGH=1, SHIFT_LEFT=0, SHIFT_RIGHT=1),
    )
    monkeypatch.setitem(sys.modules, "machine", machine)
    monkeypatch.setitem(sys.modules, "rp2", rp2)
    path = Path(__file__).resolve().parents[1] / "pico" / "main.py"
    handle = runpy.run_path(str(path))["handle"]
    handle.__globals__["time"] = SimpleNamespace(
        ticks_ms=iter(range(10000)).__next__, ticks_diff=lambda a, b: a - b
    )
    link = SimpleNamespace(call=lambda op, **args: handle(op, args))
    return FaultInjector(Bench(link, lambda event: None)), engines, handle, Engine, Pin


def test_uart_even_parity_and_stop(rig):
    faults, engines, *_ = rig
    for value in range(256):
        for error in ("none", "framing", "parity"):
            faults.uart_frame(value=value, error=error)
            engine = engines[-1]
            assert (engine.index, engine.freq, engine.running) == (1, 921600, 0)
            count, word = engine.words
            assert count == 12 and word & 1 == 0
            assert word >> 1 & 255 == value
            assert ((word >> 1) & 511).bit_count() % 2 == (error == "parity")
            assert word >> 10 & 1 == (error != "framing")
            assert word >> 11 == 3


@pytest.mark.parametrize("bits", [1, 12, 16, 31, 32])
def test_spi_msb_first(rig, bits):
    faults, engines, _, _, pin = rig
    faults.spi_frame(data=bytes.fromhex("A55A1234"), clock_bits=bits)
    engine = engines[-1]
    assert (engine.index, engine.freq, engine.running) == (2, 2000000, 0)
    assert engine.words == [bits - 1, 0xA55A1234]
    assert pin.modes[17] == (pin.OUT, 1)


def test_timeout_releases_cs(rig):
    faults, engines, _, engine, pin = rig
    engine.ready = False
    with pytest.raises(RuntimeError, match="timeout"):
        faults.spi_frame(data=b"\x00")
    assert not engines[-1].running
    assert pin.modes[17] == (pin.OUT, 1)


def test_restore_i2c_even_on_failure(rig):
    faults, _, handle, _, pin = rig
    state = handle.__globals__
    faults.i2c_reply(register=254, data=b"\x12\xff")
    with pytest.raises(AssertionError, match="DUT failed"), faults.i2c_address_nack():
        assert state["target"] is None
        assert pin.modes[4] == pin.modes[5] == (pin.IN, None)
        with pytest.raises(RigError):
            faults.i2c_reply(register=0, data=b"x")
        raise AssertionError("DUT failed")
    assert state["target"].mem[254:] == b"\x12\xff"
    handle("release", {})
    assert state["target"] is None and not any(state["mem"])
    assert pin.modes[8] == (pin.IN, None)


def test_invalid_stimuli(rig):
    faults, engines, handle, *_ = rig
    for op, args in [
        ("uart_frame", {"value": 256, "error": "none"}),
        ("uart_frame", {"value": 0, "error": "unknown"}),
        ("spi_frame", {"hexdata": "00", "clock_bits": 9}),
        ("i2c_reply", {"reg": 255, "hexdata": "abcd"}),
    ]:
        with pytest.raises(ValueError):
            handle(op, args)
    with pytest.raises(ValueError):
        faults.spi_frame(data=b"\x80", clock_bits=0)
    with pytest.raises(ValueError):
        faults.uart_frame(value=-1)
    with pytest.raises(ValueError):
        faults.i2c_reply(register=255, data=b"ab")
    assert not engines
