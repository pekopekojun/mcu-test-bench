import pytest

pytestmark = pytest.mark.loop


def test_uart_loopback(bench):
    assert bench.line("PICO0123") == "PICO0123"


def test_spi_loopback(bench):
    pattern = bytes.fromhex("00 55 aa ff 12 34")
    assert bench.spi(pattern) == pattern


@pytest.mark.parametrize("n", [1, 8, 16])
def test_pulse_feedback(bench, n):
    bench.pulse(hz=1000, count=n)
