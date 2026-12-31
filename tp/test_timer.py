"""GP10 → DUT タイマ入力。入力端子から GP11 とロジアナ DIO1 に分岐。"""

import pytest

from hil import Lab


def test_tp09_timer_and_logic_see_the_same_16_pulses(lab: Lab, evidence_dir, record):
    """TP09　パルスの実測数と MCU のカウント値を照合する。"""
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
