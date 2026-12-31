from hil import Lab, tp


@tp.case(
    id="TP07",
    category1="SPI",
    category2="マスター送受信",
    category3="正常系・ループバック",
    description="DUT を外し MOSI と MISO を接続。送信した全バイトが戻る。",
    preparation="DUTを外し、MOSIとMISOを短絡する。",
    viewpoint="全ビット固定値と交互パターンを含め、順序と値を照合する。",
)
def test_tp07_spi_loopback_preserves_bytes(lab: Lab):
    pattern = bytes.fromhex("00 55 AA FF 12 34")
    tp.expect_equal(
        actual=lab.spi.transfer(pattern),
        expected=pattern,
        description="ループバック受信データ",
    )
