"""波形発生器の出力をアナログ入力とロジアナの入力へ分岐して接続する。"""

import pytest

from hil import Lab


def test_tp01_scope_measures_16khz_25_percent_pwm(lab: Lab, evidence_dir, record):
    """TP01　16 kHz、Duty 25% の矩形波をオシロで測る。

    分類1: PWM
    分類2: 波形測定
    分類3: 正常系
    準備: AWG出力をオシロ入力に接続し、DC結合にする。
    観点: 周波数とデューティ比を独立に確認する。
    画像: scope_pwm.png オシロのPWM波形（16 kHz、25%）
    """
    with lab.awg.square(frequency_hz=16_000, duty_percent=25, low_v=0, high_v=3.3):
        waveform = lab.scope.capture()

    waveform.save(evidence_dir, "scope_pwm")
    pwm = waveform.pwm(threshold=1.65, hysteresis=0.2)
    record(
        frequency_hz=pwm.frequency_hz, duty_percent=pwm.duty_percent, cycles=pwm.cycles
    )
    assert pwm.frequency_hz == pytest.approx(16_000, rel=0.01)
    assert pwm.duty_percent == pytest.approx(25, abs=1)


def test_tp02_logic_detects_10khz_clock(lab: Lab, evidence_dir, record):
    """TP02　ロジアナの DIO0 で 10 kHz クロックを確認する。

    分類1: クロック
    分類2: デジタル入力
    分類3: 正常系
    準備: AWG出力をロジアナDIO0に接続する。
    観点: エッジ間隔からクロック周波数を確認する。
    画像: logic_clock.png DIO0のクロック波形
    """
    with lab.awg.square(frequency_hz=10_000, duty_percent=50, low_v=0, high_v=3.3):
        clock = lab.logic.capture_bit(line=0)

    clock.save(evidence_dir, "logic_clock")
    frequency_hz = clock.pwm(threshold=0.5).frequency_hz
    record(frequency_hz=frequency_hz)
    assert frequency_hz == pytest.approx(10_000, rel=0.01)


def test_tp03_scope_reads_half_of_3v3(lab: Lab, evidence_dir, record):
    """TP03　1.65 V を印加し、直流結合のオシロで平均電圧を確認する。

    分類1: 電圧
    分類2: DC測定
    分類3: 正常系
    準備: AWG出力をオシロ入力に接続し、DC結合にする。
    観点: 中間電位での測定誤差を確認する。
    画像: dc_level.png オシロの直流入力波形
    """
    with lab.awg.dc(voltage_v=1.65):
        voltage = lab.scope.capture()

    voltage.save(evidence_dir, "dc_level")
    mean_v = float(voltage.samples.mean())
    record(mean_v=mean_v)
    assert mean_v == pytest.approx(1.65, abs=0.05)
