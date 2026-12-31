"""DUT A の診断 UART で、異常検出と次の正常受信を確認する。"""

import pytest

from hil import Lab, tp


@pytest.mark.parametrize(
    "error, expected, fault_name",
    [
        ("parity", "PARITY", "パリティ異常"),
        ("framing", "FRAMING", "ストップビット異常"),
    ],
)
@tp.case(
    id="TP10",
    category1="UART",
    category2="データ受信",
    category3="異常系・{fault_name}",
    description="8E1 で{fault_name}を発生させ、正常受信への復帰を確認する。",
    preparation="診断UARTとは別のDUT RXにGP8を接続し、115200 8E1に設定する。",
    viewpoint="エラー種別を識別し、直後の正常バイトを受理できること。",
)
def test_tp10_uart_detects_bad_frame_and_recovers(
    lab: Lab, error, expected, fault_name
):
    lab.faults.uart_frame(value=0x55)
    assert lab.uart.query("UART?") == "OK:55"

    lab.faults.uart_frame(value=0x55, error=error)
    assert lab.uart.query("UART?") == expected

    lab.faults.uart_frame(value=0xA7)
    assert lab.uart.query("UART?") == "OK:A7"


@tp.case(
    id="TP11",
    category1="SPI",
    category2="スレーブ受信",
    category3="異常系・クロック不足",
    description="16クロック必要なフレームを12クロックで打ち切る。",
    preparation="診断UARTとGP17〜19を接続し、DUTをMode 0のスレーブにする。",
    viewpoint="途中でCSが解除されても次フレームの先頭に再同期できること。",
)
def test_tp11_spi_detects_early_cs_release(lab: Lab):
    lab.faults.spi_frame(data=b"\xa5\x5a")
    assert lab.uart.query("SPI?") == "OK:A5"

    lab.faults.spi_frame(data=b"\xa5\x5a", clock_bits=12)
    assert lab.uart.query("SPI?") == "SHORT"

    lab.faults.spi_frame(data=b"\x12\xed")
    assert lab.uart.query("SPI?") == "OK:12"


@tp.case(
    id="TP12",
    category1="SPI",
    category2="スレーブ受信",
    category3="異常系・反転値不一致",
    description="データと反転値の組で、反転値の1ビットを壊す。",
    preparation="診断UARTとGP17〜19を接続し、DUTをMode 0のスレーブにする。",
    viewpoint="長さが正しくても反転値が不正なら拒否し、次の正常値を受理すること。",
)
def test_tp12_spi_rejects_wrong_complement(lab: Lab):
    lab.faults.spi_frame(data=b"\xa5\x5a")
    assert lab.uart.query("SPI?") == "OK:A5"

    lab.faults.spi_frame(data=b"\xa5\x5b")
    assert lab.uart.query("SPI?") == "BAD_DATA"

    lab.faults.spi_frame(data=b"\x34\xcb")
    assert lab.uart.query("SPI?") == "OK:34"


@tp.case(
    id="TP13",
    category1="I2C",
    category2="マスター受信",
    category3="異常系・予約値",
    description="センサの予約値 0xFF を無効と判断する。",
    preparation="診断UARTとGP4・GP5を接続し、0x50にPicoだけを配置する。",
    viewpoint="通信成功時にも無効なセンサ値を識別できること。",
)
def test_tp13_i2c_rejects_reserved_sample(lab: Lab):
    lab.faults.i2c_reply(register=0x10, data=b"\x25")
    assert lab.uart.query("SAMPLE?") == "OK:25"

    lab.faults.i2c_reply(register=0x10, data=b"\xff")
    assert lab.uart.query("SAMPLE?") == "INVALID"

    lab.faults.i2c_reply(register=0x10, data=b"\x37")
    assert lab.uart.query("SAMPLE?") == "OK:37"


@tp.case(
    id="TP14",
    category1="I2C",
    category2="マスター受信",
    category3="異常系・一時的なNACK",
    description="同じアドレス 0x50 で応答を一時停止し、復帰させる。",
    preparation="診断UARTとGP4・GP5を接続し、0x50にPicoだけを配置する。",
    viewpoint="同一アドレスの応答再開後に再読出しできること。",
)
def test_tp14_i2c_recovers_after_address_nack(lab: Lab):
    lab.faults.i2c_reply(register=0x10, data=b"\x42")
    assert lab.uart.query("SAMPLE?") == "OK:42"

    with lab.faults.i2c_address_nack():
        assert lab.uart.query("SAMPLE?") == "NACK"

    assert lab.uart.query("SAMPLE?") == "OK:42"
