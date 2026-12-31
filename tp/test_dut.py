"""DUT 試験用コマンド A。波形の作成と DUT の読出しを別の操作として示す。"""

from hil import Lab, tp


@tp.case(
    id="TP04",
    category1="UART",
    category2="コマンド受信",
    category3="異常系・未定義コマンド",
    description="不正コマンドを拒否した後も応答する。",
    preparation="DUT Aの診断UARTを115200 8N1で接続する。",
    viewpoint="異常系",
    acceptance_criteria="不正要求にERRを返し、その直後のPINGにPONGを返すこと。",
)
def test_tp04_uart_recovers_after_invalid_command(lab: Lab):
    tp.expect_equal(
        actual=lab.uart.query("PING"), expected="PONG", description="初回応答"
    )
    tp.expect_equal(
        actual=lab.uart.query("BAD!"), expected="ERR", description="不正コマンド拒否"
    )
    tp.expect_equal(
        actual=lab.uart.query("PING"), expected="PONG", description="復帰後の応答"
    )


@tp.case(
    id="TP05",
    category1="タイマ",
    category2="外部パルス計数",
    category3="正常系",
    description="タイマ入力に 16 パルスを送り、取りこぼしがないことを確認する。",
    preparation="DUT Aに診断UARTを接続し、GP10をタイマ入力とGP11に分岐する。",
    viewpoint="正常系",
    acceptance_criteria="クリア直後は0で、入力パルスを取りこぼさずに計数すること。",
)
def test_tp05_timer_counts_all_16_rising_edges(lab: Lab):
    tp.expect_equal(
        actual=lab.uart.query("CLR"), expected="OK", description="カウンタクリア"
    )
    tp.expect_equal(
        actual=lab.uart.query("COUNT?"), expected="0", description="初期カウント"
    )
    lab.pulses.send(frequency_hz=16_000, count=16)
    tp.expect_equal(
        actual=lab.uart.query("COUNT?"), expected="16", description="入力後のカウント"
    )


@tp.case(
    id="TP06",
    category1="I2C",
    category2="マスター受信",
    category3="異常系・未接続アドレス",
    description="未接続の 0x51 で NACK を受けた後、0x50 のレジスタを読む。",
    preparation="DUT Aの診断UARTとI2Cを接続し、0x51は未接続にする。",
    viewpoint="異常系",
    acceptance_criteria="未接続アドレスでNACKを受けた直後にも別のデバイスから正しい値を読めること。",
)
def test_tp06_i2c_read_succeeds_after_address_nack(lab: Lab):
    lab.i2c_device.set_register(0x10, 0x5A)
    tp.expect_equal(
        actual=lab.uart.query("RD 51 10"),
        expected="NACK",
        description="未接続アドレスの応答",
    )
    tp.expect_equal(
        actual=lab.uart.query("RD 50 10"),
        expected="5A",
        description="正常アドレスの読出し",
    )
