"""DUT A の診断 UART で、異常検出と次の正常受信を確認する。"""

import pytest

from hil import Lab


@pytest.mark.parametrize(
    "error, expected", [("parity", "PARITY"), ("framing", "FRAMING")]
)
def test_tp10_uart_detects_bad_frame_and_recovers(lab: Lab, error, expected):
    """TP10　8E1 のパリティまたはストップビットを壊す。"""
    lab.faults.uart_frame(value=0x55)
    assert lab.uart.query("UART?") == "OK:55"

    lab.faults.uart_frame(value=0x55, error=error)
    assert lab.uart.query("UART?") == expected

    lab.faults.uart_frame(value=0xA7)
    assert lab.uart.query("UART?") == "OK:A7"


def test_tp11_spi_detects_early_cs_release(lab: Lab):
    """TP11　16クロック必要なフレームを12クロックで打ち切る。"""
    lab.faults.spi_frame(data=b"\xa5\x5a")
    assert lab.uart.query("SPI?") == "OK:A5"

    lab.faults.spi_frame(data=b"\xa5\x5a", clock_bits=12)
    assert lab.uart.query("SPI?") == "SHORT"

    lab.faults.spi_frame(data=b"\x12\xed")
    assert lab.uart.query("SPI?") == "OK:12"


def test_tp12_spi_rejects_wrong_complement(lab: Lab):
    """TP12　データと反転値の組で、反転値の1ビットを壊す。"""
    lab.faults.spi_frame(data=b"\xa5\x5a")
    assert lab.uart.query("SPI?") == "OK:A5"

    lab.faults.spi_frame(data=b"\xa5\x5b")
    assert lab.uart.query("SPI?") == "BAD_DATA"

    lab.faults.spi_frame(data=b"\x34\xcb")
    assert lab.uart.query("SPI?") == "OK:34"


def test_tp13_i2c_rejects_reserved_sample(lab: Lab):
    """TP13　センサの予約値 0xFF を無効と判断する。"""
    lab.faults.i2c_reply(register=0x10, data=b"\x25")
    assert lab.uart.query("SAMPLE?") == "OK:25"

    lab.faults.i2c_reply(register=0x10, data=b"\xff")
    assert lab.uart.query("SAMPLE?") == "INVALID"

    lab.faults.i2c_reply(register=0x10, data=b"\x37")
    assert lab.uart.query("SAMPLE?") == "OK:37"


def test_tp14_i2c_recovers_after_address_nack(lab: Lab):
    """TP14　同じアドレス 0x50 で応答を一時停止し、復帰させる。"""
    lab.faults.i2c_reply(register=0x10, data=b"\x42")
    assert lab.uart.query("SAMPLE?") == "OK:42"

    with lab.faults.i2c_address_nack():
        assert lab.uart.query("SAMPLE?") == "NACK"

    assert lab.uart.query("SAMPLE?") == "OK:42"
