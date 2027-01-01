import pytest

from mtb import Lab, tp


@pytest.mark.parametrize("level", [0, 1])
@pytest.mark.parametrize("iterations", [1, 100])
@tp.case(
    id="TP18",
    requirement=["DEMO-GPIO-01", "DEMO-RUN-01"],
    category1="GPIO",
    category2="繰り返し入力",
    category3="レベル{level}・{iterations}回",
    preparation="DUTを外しGP20をGP21に接続する。",
    description="GP20を{level}に固定し、GP21を{iterations}回読み取る。",
    viewpoint="連続動作",
    criteria="全ての入力が設定値と一致すること。",
)
def test_tp18_gpio_matrix(lab: Lab, evidence_dir, level, iterations):
    drive = lab.gpio.high if level else lab.gpio.low
    drive("DRIVE")

    def sample(index, rng):
        assert lab.gpio.read("SENSE") == level

    count = tp.endurance(sample, folder=evidence_dir, iterations=iterations, seed=42)
    lab.gpio.hiz("DRIVE")
    tp.expect_equal(actual=count, expected=iterations, description="連続一致回数")
