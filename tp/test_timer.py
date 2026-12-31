"""GP10 → DUT タイマ入力。入力端子から GP11 とロジアナ DIO1 に分岐。"""

from hil import Lab, tp


@tp.case(
    id="TP09",
    category1="タイマ",
    category2="外部パルス計数",
    category3="正常系・実測照合",
    description="パルスの実測数と MCU のカウント値を照合する。",
    preparation="DUT Aに診断UARTを接続し、GP10をタイマ入力、GP11、DIO1へ分岐する。",
    viewpoint="正常系",
    acceptance_criteria="入力周波数が許容範囲内で、実測エッジ数が指示数とMCUの計数値の両方に一致すること。",
)
def test_tp09_timer_and_logic_see_the_same_16_pulses(lab: Lab, evidence_dir, record):
    tp.expect_equal(
        actual=lab.uart.query("CLR"), expected="OK", description="カウンタクリア"
    )
    tp.expect_equal(
        actual=lab.uart.query("COUNT?"), expected="0", description="初期カウント"
    )

    def send_16_pulses():
        lab.pulses.send(frequency_hz=16_000, count=16)

    trace = lab.logic.capture_bit(line=1, on_armed=send_16_pulses)
    trace.save(evidence_dir, "timer_input", caption="タイマ入力の16パルス")
    count_from_mcu = int(lab.uart.query("COUNT?"))

    record(logic_edges=trace.rising_edges, mcu_count=count_from_mcu)
    tp.expect_equal(actual=trace.rising_edges, expected=16, description="入力エッジ数")
    tp.expect_range(
        actual=trace.pwm(threshold=0.5).frequency_hz,
        minimum=15840,
        maximum=16160,
        unit="Hz",
        description="入力周波数",
    )
    tp.expect_equal(
        actual=count_from_mcu,
        expected=trace.rising_edges,
        description="MCUとロジアナの計数一致",
    )
