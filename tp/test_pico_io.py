from hil import Lab, tp


@tp.case(
    id="TP17",
    category1="GPIO",
    category2="Pico入出力",
    category3="正常系",
    description="GP20のLowとHighをデジタル入力とADCで確認する。",
    preparation="DUTを外し、PicoのGP20をGP21とGP26へ分岐接続する。",
    viewpoint="正常系",
    criteria="入力論理が一致し、電圧がLowで0.2 V以下、Highで3.0～3.5 Vであること。",
)
def test_tp17_pico_loopback(lab: Lab):
    lab.gpio.low("DRIVE")
    tp.expect_equal(actual=lab.gpio.read("SENSE"), expected=0, description="Low入力")
    tp.expect_range(
        actual=lab.adc.read_voltage("VIN"),
        minimum=0,
        maximum=0.2,
        unit="V",
        description="Low電圧",
    )
    lab.gpio.high("DRIVE")
    tp.expect_equal(actual=lab.gpio.read("SENSE"), expected=1, description="High入力")
    tp.expect_range(
        actual=lab.adc.read_voltage("VIN"),
        minimum=3,
        maximum=3.5,
        unit="V",
        description="High電圧",
    )
    lab.gpio.hiz("DRIVE")
