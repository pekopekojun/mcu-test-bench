"""負荷を外した専用の電源チャネルで実施する。"""

from time import sleep


from hil import Lab, tp


@tp.case(
    id="TP08",
    category1="電源",
    category2="出力電圧設定",
    category3="正常系",
    description="電流制限 100 mA で 3.3 V を出力し、電源の実測値を読む。",
    preparation="専用チャネルから負荷を外す。",
    viewpoint="性能",
    acceptance_criteria="無負荷時の出力電圧が設定値に対する許容範囲内にあること。",
)
def test_tp08_supply_reaches_3v3(lab: Lab, record):
    with lab.power.supply(voltage_v=3.3, current_limit_a=0.1):
        sleep(0.5)
        actual_v = lab.power.measure_voltage_v()
    record(voltage_v=actual_v)
    tp.expect_range(
        actual=actual_v, minimum=3.2, maximum=3.4, unit="V", description="電源出力電圧"
    )
