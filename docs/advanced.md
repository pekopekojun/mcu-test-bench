# ドライバ統合試験の拡張機能

## 条件の組合せ・要求対応・連続運転

[TP18](../tp/test_matrix.py) を PC で試す。

```sh
python -m pytest tp/test_matrix.py --reports --requirements-json targets/requirements.example.json
```

- `@tp.case(requirement=["SWR-001","SWR-002"], ...)` で多対多の対応を指定する。ID は仕様書に合わせる。DEMO は説明用。
- `@pytest.mark.parametrize` を重ねると直積になる。TP18 は Low / High × 1 / 100 回の4ケース。値にはリテラルを使う。実機の配線や FW を自動で切り替える機能は含まない。
- Excel と HTML の「要求対応」に要求 ID・TP・結果を出力する。「未紐付け」は ID のない試験。指定した [ID一覧](../targets/requirements.example.json) のうち今回の結果にない要求は NOT RUN。未設計と実行対象外の両方を含む。
- 実機は [TP17 の設定](pico_io.md)を使い、DUT を外して GP20 と GP21 を接続する。

```sh
python -m pytest tp/test_matrix.py --hardware --rig profiles/pico_io.local.json --dut targets/pico_io.json --reports
```

```python
def check_uart(index, rng):
    assert lab.uart.query("PING") == "PONG"

count = tp.endurance(check_uart, folder=evidence_dir, iterations=10000,
                     duration_s=3600, seed=42, stop_on_failure=False)
```

上記は1万回か1時間の早い方で終了。どちらか一方も指定可能。実行中の1回は中断しない。通信自体にタイムアウトを設ける。コールバック内で乱数を使う場合は引数 rng を使用する。異常は AssertionError で通知する。既定は即停止。False でも通信例外は即停止し、判定失敗が1件でもあれば TP は失敗する。

1ケース1回の endurance 呼出しを想定。各回の番号・経過秒・失敗・シードは endurance.jsonl、累計と失敗率は「連続試験」に残る。大量ログの空き容量を確認する。USB切断で出力が残る可能性があり、負荷をつないだ無人運転は検証対象外。

## 時間測定

```python
pair = lab.logic.capture(signals=["IRQ_INPUT", "IRQ_OUTPUT"])
pair.save(evidence_dir, "latency", caption="割込み入力から応答まで")
result = pair.measure_delay("IRQ_INPUT", "IRQ_OUTPUT", repeat=100)
tp.expect_range(actual=result.max_us, minimum=0, maximum=5, unit="us", description="最大応答時間")
```

- [信号名設定](automation.md)に入力と応答のロジアナ端子を指定。例の 5 µs は仮の仕様値。DUT の割込み処理で応答ピンを立ち上げる。GPIO 操作時間も含む。
- repeat は同一取得窓内に必要な最小ペア数。両信号の立上りを順番に照合して全ペアを集計する。端で切れた応答や欠落で対応が崩れた場合はエラー。両方の信号が同時に欠落した場合は独立した刺激回数とも照合する。
- `lab.logic.measure_delay(trigger="IRQ_INPUT",response="IRQ_OUTPUT",repeat=100)` で取得と集計をまとめられる。時間はサンプル間隔単位。PC・USB の往復時間は使わない。
- `pair.measure_period("IRQ_INPUT")` と `pair.measure_width("IRQ_OUTPUT",high=True)` も同じ統計を返す。count、min_us、max_us、mean_us、std_us（母標準偏差）、jitter_us（最大－最小）を使用できる。

## SWD デバッグ

[接続手順](debug.md)を参照。--dut の elf に実行中の FW と一致する ELF / AXF、svd に対象 MCU のローカル CMSIS-SVD パスを指定する。

```python
lab.debug.wait_variable("ready", expected=1, timeout_ms=500)
lab.debug.expect_variable("error_code", expected=0)
status = lab.debug.read_variable("motor.status.error")
samples = lab.debug.read_block(0x20000000, 64)
control = lab.debug.read_register("USART1.CR1")
with lab.debug.halted():
    lab.debug.write_variable("adc_buffer[3]", 123)
```

- 構造体と固定長1次元配列は DWARF 型情報と一意なシンボルが必要。末端は1・2・4バイトの整数として扱う。符号付きは signed=True。ビットフィールド・ポインタ参照は対象外。ブロックは最大1 MiB。アドレスは対象に合わせて変更する。
- SVD は直接定義された peripheral.register を読み出す。派生・クラスタ・配列は非対応。読出しに副作用のないことを対象マニュアルでも確認する。
- 判定の期待値・実測値を帳票に出す場合は tp.expect_equal や tp.wait_until を直接使う。

```python
with lab.debug.breakpoint("HardFault_Handler") as address:
    lab.debug.resume()
    pc = lab.debug.wait_breakpoint(address, timeout_ms=1000)
    context = lab.debug.fault_context()
```

上記は停止中の MCU で例外を意図的に試験する例。ハードウェアブレークポイントを終了時に解除する。ヒット後の CPU は停止したまま。タイムアウトは実行を停止しない。停止位置の PC、LR、SP、xPSR、MSP、PSP、例外番号を記録する。スタックからの障害発生元の復元は行わない。TP 失敗時も停止状態なら failure.json に採取する。

## Pico 仮想周辺機器

[Pico 2 の初期設定](pico_setup.md#pico-setup)後、hello 応答の virtual が 1 であることを確認する。[設定例](../profiles/pico_virtual.json) の port と uid を実機に合わせる。DUT や電力段との出力競合を避け、事前に波形を確認する。

```python
with lab.peripheral.spi_slave(reply=0xA5) as sensor:
    response = lab.uart.query("SPI_READ")
    sent = sensor.received()
    tp.expect_equal(actual=sent, expected=0x12, description="マスター送信値")
    tp.expect_equal(actual=response, expected="A5", description="マスター受信値")
```

SPI_READ は製品側に実装する診断コマンド例。DUT がマスターで 0x12 を送り、受信結果を返す想定。専用バスで CS=GP17、SCK=GP18、MOSI=GP19、MISO=GP16。Mode 0、MSB first、1回8 bit、CS はアイドル High から開始。低速から試す。CS 解除まで待ってから received を呼ぶ。未完了なら None、受信値は一度だけ読み出せる。途中 CS 解除に対する再同期は非対応。

```python
with lab.peripheral.encoder(frequency_hz=2000, reverse=False):
    count = lab.uart.query("COUNT?")
with lab.peripheral.hall(frequency_hz=1000, reverse=True):
    state = lab.uart.query("HALL?")
```

AB は GP12・13（GP14 は Low）、Hall は GP12～14。周波数は信号1周期あたりの Hz（1000～100000、整数）。GP12 を最下位として AB は 0→1→3→2、Hall は 1→5→4→6→2→3。reverse で順序を反転する。ブロックを抜けると入力に戻る。3モードは排他。模擬プロファイルでは開始・停止と競合の確認までで、物理信号や DUT 応答は生成しない。
