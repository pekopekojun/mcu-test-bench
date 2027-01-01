"""DUTを外し、Pico 2の入出力を直結して確認します。"""

import pytest
from mtb import Lab, tp


@tp.case(
    id="TP19",
    category1="UART",
    category2="送受信",
    category3="正常系・ループバック",
    preparation="DUTを外しGP0とGP1を接続する。",
    description="UART0からPICO0123を送信して受信データを確認する。",
    viewpoint="正常系",
    criteria="送信した8文字と受信した文字列が一致すること。",
)
def test_tp19_uart_loopback(lab: Lab, uart_jumper):
    tp.expect_equal(
        actual=lab.uart.query("PICO0123"),
        expected="PICO0123",
        description="UART帰還文字列",
    )


@pytest.mark.parametrize("count,expected", [(1, 0b10), (8, 0xAAAA), (16, 0xAAAAAAAA)])
@tp.case(
    id="TP20",
    category1="パルス",
    category2="帰還入力",
    category3="1 kHz・{count}パルス",
    preparation="DUTを外しGP10とGP11を接続する。",
    description="GP10から1 kHzで{count}パルスを出力しGP11で読み取る。",
    viewpoint="正常系",
    criteria="各周期の前半がHigh、後半がLowの順で指定回数分読み取れること。",
)
def test_tp20_pulse_feedback(lab: Lab, count, expected):
    samples = lab.pulses.send(frequency_hz=1000, count=count, verify_feedback=False)
    tp.expect_equal(actual=samples, expected=expected, description="GP11の帰還ビット列")
