"""波形発生器の出力をアナログ入力とロジアナの入力へ分岐して接続する。"""

from hil import Lab, tp


@tp.case(
    id="TP01",
    category1="PWM",
    category2="波形測定",
    category3="正常系",
    description="16 kHz、Duty 25% の矩形波をオシロで測る。",
    preparation="AWG出力をオシロ入力に接続し、DC結合にする。",
    viewpoint="性能",
    acceptance_criteria="PWMの周波数とデューティ比がそれぞれの許容範囲内にあること。",
)
def test_tp01_scope_measures_16khz_25_percent_pwm(lab: Lab, evidence_dir, record):
    with lab.awg.square(frequency_hz=16_000, duty_percent=25, low_v=0, high_v=3.3):
        waveform = lab.scope.capture()

    waveform.save(evidence_dir, "scope_pwm", caption="オシロのPWM波形（16 kHz、25%）")
    pwm = waveform.pwm(threshold=1.65, hysteresis=0.2)
    record(
        frequency_hz=pwm.frequency_hz, duty_percent=pwm.duty_percent, cycles=pwm.cycles
    )
    tp.expect_range(
        actual=pwm.frequency_hz,
        minimum=15840,
        maximum=16160,
        unit="Hz",
        description="PWM周波数",
    )
    tp.expect_range(
        actual=pwm.duty_percent,
        minimum=24,
        maximum=26,
        unit="%",
        description="PWMデューティ比",
    )


@tp.case(
    id="TP02",
    category1="クロック",
    category2="デジタル入力",
    category3="正常系",
    description="ロジアナの DIO0 で 10 kHz クロックを確認する。",
    preparation="AWG出力をロジアナDIO0に接続する。",
    viewpoint="性能",
    acceptance_criteria="立上り間隔から求めたクロック周波数が許容範囲内にあること。",
)
def test_tp02_logic_detects_10khz_clock(lab: Lab, evidence_dir, record):
    with lab.awg.square(frequency_hz=10_000, duty_percent=50, low_v=0, high_v=3.3):
        clock = lab.logic.capture_bit(line=0)

    clock.save(evidence_dir, "logic_clock", caption="DIO0のクロック波形")
    frequency_hz = clock.pwm(threshold=0.5).frequency_hz
    record(frequency_hz=frequency_hz)
    tp.expect_range(
        actual=frequency_hz,
        minimum=9900,
        maximum=10100,
        unit="Hz",
        description="クロック周波数",
    )


@tp.case(
    id="TP03",
    category1="電圧",
    category2="DC測定",
    category3="正常系",
    description="1.65 V を印加し、直流結合のオシロで平均電圧を確認する。",
    preparation="AWG出力をオシロ入力に接続し、DC結合にする。",
    viewpoint="性能",
    acceptance_criteria="中間電位を印加したときの平均電圧が許容範囲内にあること。",
)
def test_tp03_scope_reads_half_of_3v3(lab: Lab, evidence_dir, record):
    with lab.awg.dc(voltage_v=1.65):
        voltage = lab.scope.capture()

    voltage.save(evidence_dir, "dc_level", caption="オシロの直流入力波形")
    mean_v = float(voltage.samples.mean())
    record(mean_v=mean_v)
    tp.expect_range(
        actual=mean_v, minimum=1.6, maximum=1.7, unit="V", description="直流平均電圧"
    )
