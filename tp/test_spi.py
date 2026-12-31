from hil import Lab


def test_tp07_spi_loopback_preserves_bytes(lab: Lab):
    """TP07　DUT を外し MOSI と MISO を接続。送信した全バイトが戻る。"""
    pattern = bytes.fromhex("00 55 AA FF 12 34")
    assert lab.spi.transfer(pattern) == pattern
