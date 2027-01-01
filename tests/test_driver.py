import pytest


def test_uart_recovery(dut):
    assert dut.ping()
    assert dut.rejects_invalid()
    assert dut.ping()


@pytest.mark.parametrize("hz, n", [(1000, 1), (1000, 8), (16000, 16)])
def test_input_count(bench, dut, hz, n):
    dut.clear_count()
    assert dut.count() == 0
    bench.pulse(hz=hz, count=n)
    assert dut.count() == n


@pytest.mark.i2c
@pytest.mark.parametrize("value", [0x00, 0xA5, 0xFF])
def test_i2c_register(bench, dut, value):
    bench.set_register(0x10, value)
    assert dut.read_i2c(0x50, 0x10) == value


@pytest.mark.i2c
def test_i2c_nack_recovery(bench, dut):
    bench.set_register(0x10, 0x5A)
    assert dut.read_i2c(0x51, 0x10) is None  # unpopulated address
    assert dut.read_i2c(0x50, 0x10) == 0x5A
