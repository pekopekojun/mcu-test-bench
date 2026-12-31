"""GP10 → DUT タイマ入力。入力端子から GP11 とロジアナ DIO1 に分岐。"""

import pytest

from hil import Lab


def test_tp09_timer_and_logic_see_the_same_16_pulses(lab: Lab, evidence_dir, record):
    """TP09　パルスの実測数と MCU のカウント値を照合する。

    分類1: タイマ
    分類2: 外部パルス計数
    分類3: 正常系・実測照合
    準備: DUT Aに診断UARTを接続し、GP10をタイマ入力、GP11、DIO1へ分岐する。
    観点: 入力波形とMCU計数値を照合し、刺激側の不具合を区別する。
    画像: timer_input.png タイマ入力の16パルス
    """
    assert lab.uart.query("CLR") == "OK"
    assert lab.uart.query("COUNT?") == "0"

    def send_16_pulses():
        lab.pulses.send(frequency_hz=16_000, count=16)

    trace = lab.logic.capture_bit(line=1, on_armed=send_16_pulses)
    trace.save(evidence_dir, "timer_input")
    count_from_mcu = int(lab.uart.query("COUNT?"))

    record(logic_edges=trace.rising_edges, mcu_count=count_from_mcu)
    assert trace.rising_edges == 16
    assert trace.pwm(threshold=0.5).frequency_hz == pytest.approx(16_000, rel=0.01)
    assert count_from_mcu == trace.rising_edges
