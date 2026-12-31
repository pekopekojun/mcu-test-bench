from hil import Lab, tp


@tp.case(
    id="TP16",
    category1="PWM",
    category2="相補出力",
    category3="正常系",
    description="上下アームのPWMを同時取得して両方向のデッドタイムを測定する。",
    preparation="電力段を外し20 kHzのアクティブHigh相補出力をPWM_UとPWM_UNへ接続する。",
    viewpoint="性能",
    criteria="同時Highがなく、両方向の全デッドタイムが規定内であること。",
)
def test_tp16_complementary_pwm(lab: Lab, evidence_dir):
    pair = lab.logic.capture(signals=["PWM_U", "PWM_UN"])
    pair.save(evidence_dir, "pwm_pair", caption="上下アームの相補PWM")
    tp.expect_range(
        actual=1e9 / pair.rate_hz,
        minimum=0,
        maximum=50,
        unit="ns",
        description="サンプリング間隔",
    )
    forward = pair.deadtimes_ns("PWM_U", "PWM_UN")
    reverse = pair.deadtimes_ns("PWM_UN", "PWM_U")
    tp.expect_range(
        actual=float(min(forward.min(), reverse.min())),
        minimum=950,
        maximum=1050,
        unit="ns",
        description="最短デッドタイム",
    )
    tp.expect_range(
        actual=float(max(forward.max(), reverse.max())),
        minimum=950,
        maximum=1050,
        unit="ns",
        description="最長デッドタイム",
    )
