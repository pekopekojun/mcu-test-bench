# ドライバ統合試験の拡張機能

[条件の組合せ・要求対応](#matrix) ／ [連続試験](#endurance) ／ [時間測定](#timing) ／ [SWD](#swd) ／ [Pico 2 仮想周辺](#virtual)

試験ファイルを指定するコマンドは PC から実行します。`lab` や `tp` を使う Python 例は [TP 関数内](tp_authoring.md)の抜粋です。

<a id="matrix"></a>

## 条件の組合せ・要求対応

[TP18](../tp/test_matrix.py) を PC で試します。

```sh
python -m pytest tp/test_matrix.py --reports --requirements-json targets/requirements.example.json
```

| 目的 | 指定方法 | TP18 での動作 |
|---|---|---|
| 要求との対応付け | `@tp.case(requirement=["SWR-001","SWR-002"], ...)` | 複数の要求と複数の TP を関連付け可能。DEMO は説明用の ID |
| 条件の組合せ | 固定値の `@pytest.mark.parametrize` を重ねる | Low / High × 1 / 100 回で4ケース。配線と FW は固定 |
| 要求ごとの結果 | `--reports` | Excel・HTML の「要求対応」に要求 ID、TP、結果を表示 |

**「未紐付け」** は要求 ID がない試験です。**NOT RUN** は[指定した要求一覧](../targets/requirements.example.json)のうち、今回の結果にない要求です。試験未設計と今回の実行対象外の両方を含みます。

実機は [TP17 の設定](pico_io.md)を使い、DUT を外して GP20 と GP21 を接続します。

```sh
python -m pytest tp/test_matrix.py --hardware --rig profiles/pico_io.local.json --dut targets/pico_io.json --reports
```

<a id="endurance"></a>

## 連続試験

TP18 では GPIO を繰り返し読みます。次は UART の応答確認に応用する例です。`uart` が使える機器設定と、`PING` に `PONG` を返す DUT が必要です。

```python
def check_uart(index, rng):
    assert lab.uart.query("PING") == "PONG"

count = tp.endurance(check_uart, folder=evidence_dir, iterations=10000,
                     duration_s=3600, seed=42, stop_on_failure=False)
```

| 項目 | 上の例での動作 |
|---|---|
| 終了条件 | 1万回または1時間の早い方。片方だけでも指定可能。実行中の1回は中断しないため、通信にもタイムアウトを設定 |
| 条件の再現 | コールバック内では引数 `rng` を使う。例の乱数シードは 42 |
| 判定失敗 | `AssertionError` で通知。既定は即停止。`stop_on_failure=False` なら継続し、1件でも失敗があれば最終結果は失敗 |
| 通信例外 | 設定にかかわらず即停止 |
| 各回の記録 | `endurance.jsonl` に番号、経過秒、失敗、シードを保存。1ケースにつき1回の呼出しを想定 |
| 集計 | レポートの「連続試験」に累計と失敗率を表示 |

開始前にログ用の空き容量を確認します。USB 切断で出力が残る可能性があり、負荷をつないだ無人運転は検証対象外です。

<a id="timing"></a>

## 時間測定

`--dut` で渡す JSON の `signals` に入力と応答を登録します。D2 に入力、D3 に応答をつないだ場合の例です。

```json
{"signals": {"IRQ_INPUT": 2, "IRQ_OUTPUT": 3}}
```

```python
pair = lab.logic.capture(signals=["IRQ_INPUT", "IRQ_OUTPUT"])
pair.save(evidence_dir, "latency", caption="割込み入力から応答まで")
result = pair.measure_delay("IRQ_INPUT", "IRQ_OUTPUT", repeat=100)
tp.expect_range(actual=result.max_us, minimum=0, maximum=5, unit="us", description="最大応答時間")
```

- 例の 5 µs は仮の仕様値です。DUT の割込み処理で応答ピンを立ち上げます。GPIO 操作時間も含みます。
- repeat は同一取得窓内に必要な最小ペア数です。両信号の立上りを順番に照合して全ペアを集計します。端で切れた応答や欠落で対応が崩れた場合はエラーです。両方の信号が同時に欠落した場合は独立した刺激回数とも照合します。
- `lab.logic.measure_delay(trigger="IRQ_INPUT",response="IRQ_OUTPUT",repeat=100)` で取得と集計をまとめられます。時間はサンプル間隔単位です。PC・USB の往復時間は使いません。
- `pair.measure_period("IRQ_INPUT")` と `pair.measure_width("IRQ_OUTPUT",high=True)` も同じ統計を返します。count、min_us、max_us、mean_us、std_us（母標準偏差）、jitter_us（最大－最小）を使用できます。

<a id="swd"></a>

## SWD デバッグ

[接続手順](debug.md)を参照してください。--dut の elf に実行中の FW と一致する ELF / AXF、svd に対象 MCU のローカル CMSIS-SVD パスを指定します。

```python
lab.debug.wait_variable("ready", expected=1, timeout_ms=500)
lab.debug.expect_variable("error_code", expected=0)
status = lab.debug.read_variable("motor.status.error")
samples = lab.debug.read_block(0x20000000, 64)
control = lab.debug.read_register("USART1.CR1")
with lab.debug.halted():
    lab.debug.write_variable("adc_buffer[3]", 123)
```

| 対象 | できること | 対象外 |
|---|---|---|
| 変数 | 構造体と固定長の1次元配列。末端は 1・2・4 バイトの整数として扱います。符号付きは `signed=True` | ビットフィールド、ポインタ参照 |
| ブロック読出し | 最大 1 MiB。アドレスは対象に合わせて変えます | — |
| レジスタ（SVD） | `周辺回路名.レジスタ名` で指定。周辺回路単位の派生（derivedFrom）に対応 | レジスタ単位の派生、クラスタ、配列 |

- 変数には、DWARF 型情報と一意なシンボルが必要です。
- レジスタは、読出しに副作用がないことを対象のマニュアルでも確認します。
- 期待値と実測値をレポートに出す場合は、`tp.expect_equal` や `tp.wait_until` を直接使います。

```python
with lab.debug.breakpoint("HardFault_Handler") as address:
    lab.debug.resume()
    pc = lab.debug.wait_breakpoint(address, timeout_ms=1000)
    context = lab.debug.fault_context()
```

上は、停止中の MCU で例外をわざと発生させる試験の例です。

- ハードウェアブレークポイントは終了時に解除します。**停止位置に達した後、CPU は止まったままです。** タイムアウトしても実行は止まりません。
- 記録するのは、停止位置の PC、LR、SP、xPSR、MSP、PSP、例外番号です。スタックから障害の発生元をたどる処理は行いません。
- TP が失敗したときも、停止状態なら `failure.json` に記録します。

<a id="virtual"></a>

## Pico 仮想周辺機器

[Pico 2 の初期設定](pico_setup.md#pico-setup)後、hello 応答の virtual が 1 であることを確認します。[設定例](../profiles/pico_virtual.json) の port と uid を実機に合わせます。DUT や電力段との出力競合を避け、事前に波形を確認します。

```python
with lab.peripheral.spi_slave(reply=0xA5) as sensor:
    response = lab.uart.query("SPI_READ")
    sent = sensor.received()
    tp.expect_equal(actual=sent, expected=0x12, description="マスター送信値")
    tp.expect_equal(actual=response, expected="A5", description="マスター受信値")
```

`SPI_READ` は製品側に実装する診断コマンドの例です。DUT がマスターとして 0x12 を送り、受信結果を返します。

| 項目 | 条件 |
|---|---|
| 専用バスの配線 | CS＝GP17、SCK＝GP18、MOSI＝GP19、MISO＝GP16 |
| 転送条件 | Mode 0、MSB first、1回8 bit。CS はアイドル High から開始し、低速から試す |
| 読出し | CS 解除後に `received` を呼ぶ。未完了なら `None`。受信値を読めるのは1回のみ |
| 制約 | 転送途中の CS 解除に対する再同期は非対応 |

### AB 相・Hall 信号の生成

`COUNT?` と `HALL?` は、この例では製品側に用意する診断コマンドです。同梱の [agent.c](../dut/agent.c) の `COUNT?` はタイマの計数確認用で、`HALL?` は実装していません。

```python
with lab.peripheral.encoder(frequency_hz=2000, reverse=False):
    count = lab.uart.query("COUNT?")
with lab.peripheral.hall(frequency_hz=1000, reverse=True):
    state = lab.uart.query("HALL?")
```

| 出力 | 端子 | 状態の順序（GP12 が最下位） |
|---|---|---|
| AB 相 | GP12・13、GP14 は Low | 0 → 1 → 3 → 2 |
| Hall | GP12～14 | 1 → 5 → 4 → 6 → 2 → 3 |

周波数は信号1周期あたり 1,000～100,000 Hz の整数で指定します。`reverse` で順序を反転し、ブロックを抜けると端子は入力に戻ります。

この節の例は模擬では合格しません。TP にするときは [`hardware_only`](AI_TP_Guide.md#unsupported) を付けます。

SPI・AB 相・Hall は同時に使えません。模擬プロファイルでは開始・停止と競合を確認できます。物理信号と DUT 応答は生成しません。
