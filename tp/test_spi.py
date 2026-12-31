from hil import Lab


def test_tp07_spi_loopback_preserves_bytes(lab: Lab):
    """TP07　DUT を外し MOSI と MISO を接続。送信した全バイトが戻る。

    分類1: SPI
    分類2: マスター送受信
    分類3: 正常系・ループバック
    準備: DUTを外し、MOSIとMISOを短絡する。
    観点: 全ビット固定値と交互パターンを含め、順序と値を照合する。
    """
    pattern = bytes.fromhex("00 55 AA FF 12 34")
    assert lab.spi.transfer(pattern) == pattern
