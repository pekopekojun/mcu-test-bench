"""Exercise actual bridge dispatch and FIFO packing with fake MicroPython peripherals."""

import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar

import pytest

from mtb.bench import Bench, RigError
from mtb.faults import FaultInjector


@pytest.fixture
def rig(monkeypatch):
    class Pin:
        IN, OUT, PULL_DOWN = 0, 1, 2
        modes: ClassVar[dict] = {}

        def value(self):
            return 1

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

    class DMA:
        count = 0
        ctrl = 8

        def pack_ctrl(self, **kwargs):
            assert kwargs == dict(size=2, inc_read=True, inc_write=False, treq_sel=8)
            return 8

        def config(self, read, write, count, ctrl, trigger):
            assert len(read) == count and read.itemsize == 4 and ctrl == 8 and trigger
            assert write.index == 4
            write.words.extend(read)
            self.engine = write

        def unpack_ctrl(self, ctrl):
            return {"ahb_err": False}

        def close(self):
            self.engine.closed = True

    rp2 = SimpleNamespace(
        DMA=DMA,
        asm_pio=lambda **kw: lambda fn: fn,
        StateMachine=Engine,
        PIO=SimpleNamespace(
            IN_LOW=0, OUT_LOW=0, OUT_HIGH=1, SHIFT_LEFT=0, SHIFT_RIGHT=1
        ),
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


def test_pico_io_dispatch(rig):
    from mtb.pico_io import PicoIO

    _, engines, handle, _, pins = rig
    hw = Bench(
        SimpleNamespace(call=lambda op, **kw: handle(op, kw)), lambda event: None
    )
    io = PicoIO(hw, {"A": 12, "B": 13, "VIN": 26})
    assert hw.hello["io"] == 1
    io.high("A")
    assert pins.modes[12] == (pins.OUT, 1)
    io.hiz("A")
    assert pins.modes[12] == (pins.IN, None)
    io.pulse("A", width_us=10)
    assert engines[-1].words == [18]
    assert engines[-1].freq == 2_000_000
    assert pins.modes[12] == (pins.OUT, 0)
    with io() as seq:
        seq.high("B")
        seq.wait_us(1)
        seq.high("A")
        seq.wait_us(10)
        seq.low("A")
        seq.wait_us(5)
        seq.low("B")
    seq.run()
    assert engines[-1].freq == 8_000_000
    assert engines[-1].words == [3, 34, 1187, 546, 32]
    assert engines[-1].closed
    assert all(pins.modes[n] == (pins.OUT, 0) for n in range(12, 16))
    for _ in range(1020):
        seq.wait_us(1)
    seq.run()
    assert engines[-1].words[0] == 1023
    with pytest.raises(ValueError):
        seq.wait_us(1)
    machine = handle.__globals__["machine"]
    machine.ADC = lambda pin: SimpleNamespace(read_u16=lambda: 32768)
    assert io.read_voltage("VIN") == pytest.approx(1.65, abs=0.0001)
    stopped = []
    machine.PWM = lambda pin, **kw: SimpleNamespace(deinit=lambda: stopped.append(kw))
    io.start("A", frequency_hz=10000, duty=50)
    with pytest.raises(ValueError):
        io.low("A")
    with pytest.raises(ValueError):
        seq.run()
    io.stop("A")
    assert stopped == [{"freq": 10000, "duty_u16": 32768}]
    io.start("B", frequency_hz=5000, duty=25)
    handle("release", {})
    assert len(stopped) == 2
    assert pins.modes[13] == (pins.IN, None)


@pytest.mark.parametrize(
    "op,args",
    [
        ("gpio_write", {"pin": 0, "level": 1}),
        ("gpio_write", {"pin": 26, "level": 1}),
        ("pulse", {"pin": 2, "width_us": 0}),
        ("pwm_start", {"pin": 2, "hz": 0, "duty": 50}),
        ("adc", {"pin": 2}),
        ("sequence", {"steps": [(16, 1)]}),
        ("sequence", {"steps": [(1, 5)] * 1025}),
    ],
)
def test_bad_io_command(rig, op, args):
    _, engines, handle, *_ = rig
    with pytest.raises(ValueError):
        handle(op, args)
    assert not engines


def test_virtual(rig):
    from mtb.bridge import Peripheral

    _, engines, handle, _, pins = rig
    v = Peripheral(
        Bench(SimpleNamespace(call=lambda op, **kw: handle(op, kw)), lambda e: None)
    )
    with v.spi_slave(reply=0xA5):
        assert engines[-1].index == 9
        assert engines[-1].words == [0xA5000000]
        assert v.received() == 0
        with pytest.raises(ValueError):
            handle("spi_frame", {})
    assert pins.modes[16] == (pins.IN, None)
    for method, states in [(v.encoder, [0, 1, 3, 2]), (v.hall, [1, 5, 4, 6, 2, 3])]:
        with method(frequency_hz=1234, reverse=True):
            engine = engines[-1]
            assert engine.index == 8
            assert engine.freq == 1234 * 5 * len(states)
            assert [
                engine.words[0] >> (3 * i + 3) & 7 for i in range(len(states))
            ] == states[::-1]
            with pytest.raises(ValueError):
                handle("gpio_write", dict(pin=12, level=1))
        assert not engine.running


def test_board_and_version_guards(rig):
    _, _, handle, *_ = rig
    check = handle.__globals__["check_board"]
    assert check("RPI_PICO2") == "RPI_PICO2"
    for build in ("RPI_PICO", "RPI_PICO2_W", "RPI_PICO2-RISCV", None):
        with pytest.raises(RuntimeError):
            check(build)
    for hello in ({"api": 1}, {"api": 2, "build": "RPI_PICO"}):
        with pytest.raises(RigError, match="Pico 2"):
            Bench(SimpleNamespace(call=lambda op: hello), lambda event: None)


def test_dma_timeout_releases_channel(rig):
    _, engines, handle, engine, _ = rig
    engine.ready = False
    with pytest.raises(RuntimeError, match="timeout"):
        handle("sequence", {"steps": [[1, 10]]})
    assert engines[-1].closed and not engines[-1].running


def test_panel_gpio_aliases(rig):
    from mtb.pico_io import PicoIO
    from mtb.plan import configure

    _, _, handle, _, pins = rig
    target = Path(__file__).resolve().parents[1] / "targets" / "pico_io.json"
    profile = {"devices": {"bridge": {"driver": "pico"}}, "roles": {}}
    config, _ = configure(profile, target, hardware=False, flash=False)
    io = PicoIO(
        SimpleNamespace(call=lambda op, **kw: handle(op, kw)),
        config["devices"]["bridge"]["pins"],
    )
    groups = {
        "P": (2, 3),
        "Q": (12, 13, 14, 15),
        "T": (10, 11, 9),
        "X": (20, 21, 22),
    }
    for group, numbers in groups.items():
        for i, pin in enumerate(numbers, 1):
            name = f"{group}{i}"
            io.high(name)
            assert pins.modes[pin] == (pins.OUT, 1)
            assert io.read(name) == 1 and pins.modes[pin] == (pins.IN, None)
            io.low(name)
            assert pins.modes[pin] == (pins.OUT, 0)
            io.hiz(name)
            assert pins.modes[pin] == (pins.IN, None)


@pytest.mark.parametrize("pin", [10, 11])
def test_timer_gpio_shared_with_burst(rig, pin):
    from mtb.faults import SimPico

    _, engines, handle, _, pins = rig
    handle.__globals__["machine"].PWM = lambda *a, **kw: SimpleNamespace(
        deinit=lambda: None
    )
    sim = SimPico("a")
    for call, error in [
        (handle, ValueError),
        (lambda op, args: sim.call(op, **args), RigError),
    ]:
        call("pwm_start", dict(pin=pin, hz=1000, duty=50))
        with pytest.raises(error, match="stop PWM"):
            call("burst", dict(hz=1000, count=2))
        call("pwm_stop", dict(pin=pin))
        call("gpio_write", dict(pin=11, level=1))
        call("burst", dict(hz=1000, count=2))
    assert len(engines) == 1
    assert pins.modes[10] == (pins.OUT, 0) and pins.modes[11] == (pins.IN, None)
    assert sim.levels == {10: 0}


def test_firmware_session_expiry(rig, monkeypatch):
    import io
    import json
    import select

    _, _, handle, *_ = rig
    ns = handle.__globals__
    assert handle("heartbeat", {}) is True
    assert not ns["expired"](10, 30009)
    assert ns["expired"](10, 30010)

    def packet(seq, op):
        return "@" + json.dumps(dict(seq=seq, op=op, args={})) + "\n"

    stream = io.StringIO(packet(1, "hello") + "@partial")
    calls = []
    now = [0]

    class Poll:
        def register(self, *args):
            pass

        def poll(self, timeout):
            if stream.tell() < len(stream.getvalue()):
                return [1]
            if not now[0]:
                now[0] = 30000
                return []
            assert calls == [0, 30000]
            raise KeyboardInterrupt

    monkeypatch.setattr(select, "POLLIN", 1, raising=False)
    monkeypatch.setattr(select, "poll", Poll, raising=False)
    monkeypatch.setitem(ns, "sys", SimpleNamespace(stdin=stream))
    monkeypatch.setitem(ns, "release", lambda: calls.append(now[0]))
    monkeypatch.setattr(ns["time"], "ticks_ms", lambda: now[0])
    with pytest.raises(KeyboardInterrupt):
        ns["serve"]()


def test_wrong_runtime_version():
    hello = dict(api=2, build="RPI_PICO2", fw="2.0.0")
    with pytest.raises(RigError, match="2.0.0"):
        Bench(SimpleNamespace(call=lambda op: hello), lambda event: None)
