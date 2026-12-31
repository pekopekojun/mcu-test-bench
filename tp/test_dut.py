"""DUT 試験用コマンド A。波形の作成と DUT の読出しを別の操作として示す。"""

from hil import Lab, tp


@tp.case(
    id="TP04",
    category1="UART",
    category2="コマンド受信",
    category3="異常系・未定義コマンド",
    description="不正コマンドを拒否した後も応答する。",
    preparation="DUT Aの診断UARTを115200 8N1で接続する。",
    viewpoint="不正要求を拒否しても次の要求を処理できること。",
)
def test_tp04_uart_recovers_after_invalid_command(lab: Lab):
    assert lab.uart.query("PING") == "PONG"
    assert lab.uart.query("BAD!") == "ERR"
    assert lab.uart.query("PING") == "PONG"


@tp.case(
    id="TP05",
    category1="タイマ",
    category2="外部パルス計数",
    category3="正常系",
    description="タイマ入力に 16 パルスを送り、取りこぼしがないことを確認する。",
    preparation="DUT Aに診断UARTを接続し、GP10をタイマ入力とGP11に分岐する。",
    viewpoint="初期値と入力後の値を比較し、取りこぼしを検出する。",
)
def test_tp05_timer_counts_all_16_rising_edges(lab: Lab):
    assert lab.uart.query("CLR") == "OK"
    assert lab.uart.query("COUNT?") == "0"
    lab.pulses.send(frequency_hz=16_000, count=16)
    assert lab.uart.query("COUNT?") == "16"


@tp.case(
    id="TP06",
    category1="I2C",
    category2="マスター受信",
    category3="異常系・未接続アドレス",
    description="未接続の 0x51 で NACK を受けた後、0x50 のレジスタを読む。",
    preparation="DUT Aの診断UARTとI2Cを接続し、0x51は未接続にする。",
    viewpoint="存在しないアドレスへのアクセス後も別のデバイスを読めること。",
)
def test_tp06_i2c_read_succeeds_after_address_nack(lab: Lab):
    lab.i2c_device.set_register(0x10, 0x5A)
    assert lab.uart.query("RD 51 10") == "NACK"
    assert lab.uart.query("RD 50 10") == "5A"
