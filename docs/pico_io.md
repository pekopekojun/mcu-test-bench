# Pico 2 の入出力と仮想周辺機器

[GPIO](#gpio) ／ [TP17](#tp17) ／ [操作例](#operations) ／ [シーケンス](#sequence) ／ [仮想周辺機器](#virtual)

[Pico側 MicroPython](../pico/main.py) ／ [PC側 API](../mtb/pico_io.py) ／ [TP17](../tp/test_pico_io.py)

<a id="gpio"></a>

## 共通基板の GPIO を使う

[手配線パネル](../hardware/README.md)の P1～P2、Q1～Q4、T1～T3、X1～X3 は、`--dut targets/pico_io.json` を指定すると端子名で操作できます。Solo は J2 に Pico 2 を1台搭載します。P1・P2・T3 を GPIO に使うときは対象の JP-M の中央と右を接続します。Q・X・T1・T2 と ADC はジャンパ操作不要です。

```python
lab.gpio.high("P1")       # GP2 から DUT に High を出力
level = lab.gpio.read("T2")  # GP11 で DUT の応答を読む
lab.gpio.hiz("P1")        # 出力を解除
```

- GP10・GP11 では PWM 停止後に帰還付きパルスを使います。`lab.pulses.send` は GP11 を入力、GP10 を出力に切り替え、終了時に GP10 を Low にします。
- Q1～Q4 は AB 相・Hall 生成中に GPIO 操作できません。シーケンスを実行すると4本とも出力になります。

<a id="tp17"></a>

## TP17 で確認する配線

[targets/pico_io.json](../targets/pico_io.json) が TP 内の信号名と端子を対応付けます。GP 番号と物理ピン番号を区別してください。

| 信号名 | GP 番号 | 物理ピン | 役割 |
|---|---|---|---|
| `DRIVE` | GP20 | 26 | Low / High を出力 |
| `SENSE` | GP21 | 27 | GPIO で論理レベルを確認 |
| `VIN` | GP26 | 31 | ADC で電圧を確認 |

## TP17 を実行する

[初期設定と単体確認](pico_setup.md)を先に済ませます。そこで作った `profiles/pico.local.json` をそのまま使います。

DUT を外し、USB を抜いた状態で GP20 から GP21 と GP26 の両方に配線します。USB を再接続して次を実行します。

```powershell
python -m pytest -v tp/test_pico_io.py --hardware --rig profiles/pico.local.json --dut targets/pico_io.json --reports
```

TP17 は Low / High を GPIO と ADC で確認します。実機なしなら `python -m pytest -v tp/test_pico_io.py --reports`です。模擬入力はこの配線の理想値で、波形や電気特性は再現しません。

<a id="operations"></a>

## TP 内の操作例（追加配線あり）

以下では TP17 の3本に加えて `TRIGGER`（GP12）、`CLOCK`（GP22）、シーケンスでは `GATE`（GP13）を使います。

[信号名設定](../targets/pico_io.json)の pico_pins に GP 番号を記載します。測定器用の signals と独立しています。番号を直接渡すこともできます。

| 用途 | 対応 GP | 設定 |
|---|---|---|
| 汎用 GPIO、単発パルス、PWM | 2、3、6、7、9～15、20～22 | GP6・7 は手配線パネルに出していません |
| 単発パルス | 同上 | High 1～100000 µs、終了後 Low |
| 連続 PWM | 同上 | 1出力、100 Hz～1 MHz、Duty 1～99 %、整数指定 |
| ADC | 26～28 | 単発、0～65535 に換算。電圧は rig の reference_v（既定 3.3 V）から計算 |
| シーケンス | 12～15 全4本 | 1～1024状態、各1～20000 µs、整数指定 |

```python
lab.gpio.high("DRIVE")
value = lab.gpio.read("SENSE")
volts = lab.adc.read_voltage("VIN")
raw = lab.adc.read_raw("VIN")
lab.gpio.low("DRIVE")
lab.gpio.hiz("DRIVE")
lab.gpio.pulse("TRIGGER", width_us=10)
lab.pwm.start("CLOCK", frequency_hz=10000, duty=50)
# ここで測定する
lab.pwm.stop("CLOCK")
```

| 操作 | 端子の状態 |
|---|---|
| `read` | 対象の端子を入力に切り替えます |
| `hiz`、PWM の停止 | プルなしの入力になります |
| PWM の動作中 | ほかの操作の前に、PWM を停止します |
| TP の正常終了 | 出力を解除します。通信が切れたときは[停止時の動作](pico_maintenance.md#stop)を参照してください |

<a id="sequence"></a>

## 時間指定シーケンス

**GP12～15 の4本すべてを出力に切り替えます。** 未指定ピンも Low になるため、4本とも他の出力から外して使います。以下では GP13 を High にしてから 5 µs 後に GP12 を 10 µs だけ High にします。

```python
with lab.sequence() as seq:
    seq.high("GATE")
    seq.wait_us(5)
    seq.high("TRIGGER")
    seq.wait_us(10)
    seq.low("TRIGGER")
    seq.wait_us(5)
    seq.low("GATE")

seq.run()
```

- wait_us までの変更を同時に反映します。最後に待ち時間を省いた変更も1状態（1 µs）として数えます。終了後は最終レベルを保持します。
- 全ステップを USB で一括送信し、Pico 2 の中で時間を作ります。最長は 20.48 秒です。実行中は次のコマンドを処理しません。
- PC から見た開始時刻と終了応答には、USB などの遅れが含まれます。出力の精度は実機で確認します。
- GP10 から決まった個数のパルスを出すときは、lab.pulses.send を使います。

<a id="virtual"></a>

## 仮想周辺機器

Pico 2 を SPI のセンサや、回転センサの代わりにします。[初期設定](pico_setup.md#pico-setup)で作った `profiles/pico.local.json` を使います。DUT や電力段との出力競合を避け、事前に波形を確認します。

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

SPI・AB 相・Hall は同時に使えません。模擬では、開始・停止と競合だけを確認できます。物理信号と DUT の応答は生成しません。
