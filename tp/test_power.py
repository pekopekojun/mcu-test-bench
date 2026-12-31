"""負荷を外した専用の電源チャネルで実施する。"""

from time import sleep

import pytest

from hil import Lab


def test_tp08_supply_reaches_3v3(lab: Lab, record):
    """TP08　電流制限 100 mA で 3.3 V を出力し、電源の実測値を読む。

    分類1: 電源
    分類2: 出力電圧設定
    分類3: 正常系
    準備: 専用チャネルから負荷を外す。
    観点: 設定値に対する無負荷時の出力誤差を確認する。
    """
    with lab.power.supply(voltage_v=3.3, current_limit_a=0.1):
        sleep(0.5)
        actual_v = lab.power.measure_voltage_v()
    record(voltage_v=actual_v)
    assert actual_v == pytest.approx(3.3, abs=0.1)
