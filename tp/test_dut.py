"""DUT 試験用コマンド A。波形の作成と DUT の読出しを別の操作として示す。"""

from hil import Lab


def test_tp04_uart_recovers_after_invalid_command(lab: Lab):
    """TP04　不正コマンドを拒否した後も応答する。"""
    assert lab.uart.query("PING") == "PONG"
    assert lab.uart.query("BAD!") == "ERR"
    assert lab.uart.query("PING") == "PONG"


def test_tp05_timer_counts_all_16_rising_edges(lab: Lab):
    """TP05　タイマ入力に 16 パルスを送り、取りこぼしがないことを確認する。"""
    assert lab.uart.query("CLR") == "OK"
    assert lab.uart.query("COUNT?") == "0"
    lab.pulses.send(frequency_hz=16_000, count=16)
    assert lab.uart.query("COUNT?") == "16"


def test_tp06_i2c_read_succeeds_after_address_nack(lab: Lab):
    """TP06　未接続の 0x51 で NACK を受けた後、0x50 のレジスタを読む。"""
    lab.i2c_device.set_register(0x10, 0x5A)
    assert lab.uart.query("RD 51 10") == "NACK"
    assert lab.uart.query("RD 50 10") == "5A"
