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
    viewpoint="異常系",
    acceptance_criteria="エラー種別を識別し、直後の正常バイトを受理できること。",
)
def test_tp10_uart_detects_bad_frame_and_recovers(
    lab: Lab, error, expected, fault_name
):
    lab.faults.uart_frame(value=0x55)
    tp.expect_equal(
        actual=lab.uart.query("UART?"), expected="OK:55", description="UART正常受信"
    )

    lab.faults.uart_frame(value=0x55, error=error)
    tp.expect_equal(
        actual=lab.uart.query("UART?"), expected=expected, description="UARTエラー種別"
    )

    lab.faults.uart_frame(value=0xA7)
    tp.expect_equal(
        actual=lab.uart.query("UART?"), expected="OK:A7", description="UART復帰後の受信"
    )


@tp.case(
    id="TP11",
    category1="SPI",
    category2="スレーブ受信",
    category3="異常系・クロック不足",
    description="16クロック必要なフレームを12クロックで打ち切る。",
    preparation="診断UARTとGP17〜19を接続し、DUTをMode 0のスレーブにする。",
    viewpoint="異常系",
    acceptance_criteria="CSの途中解除でクロック不足を検出し、次の正常フレームを受理できること。",
)
def test_tp11_spi_detects_early_cs_release(lab: Lab):
    lab.faults.spi_frame(data=b"\xa5\x5a")
    tp.expect_equal(
        actual=lab.uart.query("SPI?"), expected="OK:A5", description="SPI正常受信"
    )

    lab.faults.spi_frame(data=b"\xa5\x5a", clock_bits=12)
    tp.expect_equal(
        actual=lab.uart.query("SPI?"),
        expected="SHORT",
        description="クロック不足の検出",
    )

    lab.faults.spi_frame(data=b"\x12\xed")
    tp.expect_equal(
        actual=lab.uart.query("SPI?"), expected="OK:12", description="SPI再同期後の受信"
    )


@tp.case(
    id="TP12",
    category1="SPI",
    category2="スレーブ受信",
    category3="異常系・反転値不一致",
    description="データと反転値の組で、反転値の1ビットを壊す。",
    preparation="診断UARTとGP17〜19を接続し、DUTをMode 0のスレーブにする。",
    viewpoint="異常系",
    acceptance_criteria="反転値が不一致のフレームを拒否し、次の正常値を受理できること。",
)
def test_tp12_spi_rejects_wrong_complement(lab: Lab):
    lab.faults.spi_frame(data=b"\xa5\x5a")
    tp.expect_equal(
        actual=lab.uart.query("SPI?"), expected="OK:A5", description="SPI正常受信"
    )

    lab.faults.spi_frame(data=b"\xa5\x5b")
    tp.expect_equal(
        actual=lab.uart.query("SPI?"),
        expected="BAD_DATA",
        description="反転値不一致の検出",
    )

    lab.faults.spi_frame(data=b"\x34\xcb")
    tp.expect_equal(
        actual=lab.uart.query("SPI?"), expected="OK:34", description="SPI復帰後の受信"
    )


@tp.case(
    id="TP13",
    category1="I2C",
    category2="マスター受信",
    category3="異常系・予約値",
    description="センサの予約値 0xFF を無効と判断する。",
    preparation="診断UARTとGP4・GP5を接続し、0x50にPicoだけを配置する。",
    viewpoint="異常系",
    acceptance_criteria="予約値を無効と判定し、次の正常値を受理できること。",
)
def test_tp13_i2c_rejects_reserved_sample(lab: Lab):
    lab.faults.i2c_reply(register=0x10, data=b"\x25")
    tp.expect_equal(
        actual=lab.uart.query("SAMPLE?"), expected="OK:25", description="センサ正常値"
    )

    lab.faults.i2c_reply(register=0x10, data=b"\xff")
    tp.expect_equal(
        actual=lab.uart.query("SAMPLE?"), expected="INVALID", description="予約値の拒否"
    )

    lab.faults.i2c_reply(register=0x10, data=b"\x37")
    tp.expect_equal(
        actual=lab.uart.query("SAMPLE?"),
        expected="OK:37",
        description="予約値受信後の復帰",
    )


@tp.case(
    id="TP14",
    category1="I2C",
    category2="マスター受信",
    category3="異常系・一時的なNACK",
    description="同じアドレス 0x50 で応答を一時停止し、復帰させる。",
    preparation="診断UARTとGP4・GP5を接続し、0x50にPicoだけを配置する。",
    viewpoint="異常系",
    acceptance_criteria="応答停止中はNACKを検出し、応答再開後に同一アドレスから元の値を読めること。",
)
def test_tp14_i2c_recovers_after_address_nack(lab: Lab):
    lab.faults.i2c_reply(register=0x10, data=b"\x42")
    tp.expect_equal(
        actual=lab.uart.query("SAMPLE?"),
        expected="OK:42",
        description="応答停止前の受信",
    )

    with lab.faults.i2c_address_nack():
        tp.expect_equal(
            actual=lab.uart.query("SAMPLE?"),
            expected="NACK",
            description="アドレスNACK検出",
        )

    tp.expect_equal(
        actual=lab.uart.query("SAMPLE?"),
        expected="OK:42",
        description="応答再開後の受信",
    )
