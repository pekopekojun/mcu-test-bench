"""Exercise both DUT dialects independently of physical wiring."""

import pytest
from mtb.bench import Bench, RigError
from mtb.sim_pico import SimPico


class ProtocolLink(SimPico):
    def __init__(self, family, inject):
        super().__init__()
        self.family, self.inject = family, inject

    def call(self, op, **args):
        if op == "burst":
            samples = super().call(op, **args)
            if self.inject == "lost-edge":
                self.edges -= 1
            return 0 if self.inject == "open-wire" else samples
        if op != "line" or self.family == "a":
            return super().call(op, **args)
        line = args["text"]
        if line == "HELLO":
            return "READY"
        if line == "C=0":
            self.edges = 0
            return "ACK"
        if line == "C?":
            return f"C={self.edges}"
        if line.startswith("READ,"):
            _, addr, reg = line.split(",")
            if int(addr) != 80:
                return "NO_ACK"
            return "D=%d" % self.mem.get(int(reg), 0)
        return "ERROR"


class Dut:
    """Map board-specific ASCII commands into a common test vocabulary."""

    def __init__(self, bench, family):
        if family not in ("a", "b"):
            raise ValueError(family)
        self.io = bench
        self.a = family == "a"

    def ping(self):
        return self.io.query("PING" if self.a else "HELLO") == (
            "PONG" if self.a else "READY"
        )

    def rejects_invalid(self):
        return self.io.query("BAD!") == ("ERR" if self.a else "ERROR")

    def clear_count(self):
        reply = self.io.query("CLR" if self.a else "C=0")
        if reply != ("OK" if self.a else "ACK"):
            raise AssertionError(f"Counter reset rejected: {reply!r}")

    def count(self):
        reply = self.io.query("COUNT?" if self.a else "C?")
        if not self.a:
            if not reply.startswith("C="):
                raise AssertionError(f"Invalid reply: {reply!r}")
            reply = reply[2:]
        if not reply.isdecimal():
            raise AssertionError(f"Invalid pulse count: {reply!r}")
        return int(reply)

    def read_i2c(self, addr, reg):
        if self.a:
            r = self.io.query(f"RD {addr:02X} {reg:02X}")
            if r == "NACK":
                return None
            if len(r) != 2 or any(c not in "0123456789abcdefABCDEF" for c in r):
                raise AssertionError(f"Invalid I2C reply: {r!r}")
            return int(r, 16)
        r = self.io.query(f"READ,{addr},{reg}")
        if r == "NO_ACK":
            return None
        if not r.startswith("D=") or not r[2:].isdecimal():
            raise AssertionError(f"Invalid I2C reply: {r!r}")
        return int(r[2:])


@pytest.fixture(params=["a", "b"])
def pair(request):
    family = request.param
    bench = Bench(ProtocolLink(family, "none"), lambda event: None)
    return bench, Dut(bench, family)


def test_uart_recovery(pair):
    _, dut = pair
    assert dut.ping()
    assert dut.rejects_invalid()
    assert dut.ping()


@pytest.mark.parametrize("hz, n", [(1000, 1), (1000, 8), (16000, 16)])
def test_input_count(pair, hz, n):
    bench, dut = pair
    dut.clear_count()
    assert dut.count() == 0
    bench.send(frequency_hz=hz, count=n)
    assert dut.count() == n


@pytest.mark.parametrize("value", [0x00, 0xA5, 0xFF])
def test_i2c_register(pair, value):
    bench, dut = pair
    bench.set_register(0x10, value)
    assert dut.read_i2c(0x50, 0x10) == value


def test_i2c_nack_recovery(pair):
    bench, dut = pair
    bench.set_register(0x10, 0x5A)
    assert dut.read_i2c(0x51, 0x10) is None  # unpopulated address
    assert dut.read_i2c(0x50, 0x10) == 0x5A


@pytest.mark.parametrize("family", ["a", "b"])
def test_injection(family):
    broken = Bench(ProtocolLink(family, "open-wire"), lambda event: None)
    with pytest.raises(RigError, match="GP11"):
        broken.send(count=8, frequency_hz=1000)
    lost = Bench(ProtocolLink(family, "lost-edge"), lambda event: None)
    lost.send(count=8, frequency_hz=1000)
    assert Dut(lost, family).count() == 7
