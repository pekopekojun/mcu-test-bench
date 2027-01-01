"""Exercise both DUT dialects independently of physical wiring."""

import pytest
from mtb.bench import Bench, Dut, SimLink, RigError


@pytest.fixture(params=["a", "b"])
def pair(request):
    family = request.param
    bench = Bench(SimLink(family, "none"), lambda event: None)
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
    bench.pulse(hz=hz, count=n)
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
    broken = Bench(SimLink(family, "open-wire"), lambda event: None)
    with pytest.raises(RigError, match="GP11"):
        broken.pulse(count=8, hz=1000)
    lost = Bench(SimLink(family, "lost-edge"), lambda event: None)
    lost.pulse(count=8, hz=1000)
    assert Dut(lost, family).count() == 7
