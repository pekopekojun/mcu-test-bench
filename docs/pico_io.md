# Pico 2 の GPIO・PWM・ADC・シーケンス

[Pico側 MicroPython](../pico/main.py) ／ [PC側 API](../hil/pico_io.py) ／ [TP17](../tp/test_pico_io.py)

## TP17 で確認する配線

[targets/pico_io.json](../targets/pico_io.json) が TP 内の信号名と端子を対応付けます。GP 番号と物理ピン番号を区別してください。

| 信号名 | GP 番号 | 物理ピン | 役割 |
|---|---|---|---|
| `DRIVE` | GP20 | 26 | Low / High を出力 |
| `SENSE` | GP21 | 27 | GPIO で論理レベルを確認 |
| `VIN` | GP26 | 31 | ADC で電圧を確認 |

## 初回セットアップ

[共通の初期設定](pico_setup.md#pico-setup)で main.py を転送する。以下は COM7 の例。

DUT を外し、USB を抜いた状態で GP20 から GP21 と GP26 の両方に配線する。USB を再接続して次を実行する。

```powershell
python -m hil.identify --pico COM7
Copy-Item profiles/pico_io.json profiles/pico_io.local.json
```

応答の `io` が `1` であることを確認し、コピーした設定の `port` と `uid` を合わせる。コピーは初回だけ。

```powershell
python -m pytest -v tp/test_pico_io.py --hardware --rig profiles/pico_io.local.json --dut targets/pico_io.json --reports
```

TP17 は Low / High を GPIO と ADC で確認する。実機なしなら `python -m pytest -v tp/test_pico_io.py --reports`。模擬入力はこの配線の理想値で、波形や電気特性は再現しない。

## TP 内の操作例（追加配線あり）

以下では TP17 の3本に加えて `TRIGGER`（GP12）、`CLOCK`（GP22）、シーケンスでは `GATE`（GP13）を使います。

[信号名設定](../targets/pico_io.json)の pico_pins に GP 番号を記載する。測定器用の signals と独立している。番号を直接渡すこともできる。

| 用途 | 対応 GP | 設定 |
|---|---|---|
| 汎用 GPIO、単発パルス、PWM | 2、3、6、7、9、12～15、20～22 | 通信と既存のパルス計数用ピンを除外 |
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

read は対象を入力に切り替える。hiz と PWM 停止時はプルなし入力。PWM 動作中の端子は停止してから切り替える。通常の TP 終了時に出力を解除する。USB 切断時の自動解除は保証しない。

## 時間指定シーケンス

**GP12～15 の4本すべてを出力に切り替える。** 未指定ピンも Low になるため、4本とも他の出力から外して使う。以下では GP13 を High にしてから 5 µs 後に GP12 を 10 µs だけ High にする。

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

- wait_us までの変更を同時に反映する。最後に待ち時間を省いた変更も1状態（1 µs）として数える。終了後は最終レベルを保持する。
- 単発は SM5、シーケンスは SM4。全ステップを USB で一括送信し、Pico 2 の RAM から DMA で PIO に転送する。最大 20.48 秒。実行中は次の USB コマンドを処理しない。PC からの開始時刻と終了応答には USB 等の遅延がある。出力の精度は実機で確認する。
- GP10 の指定個数出力は lab.pulses.send を使用する。別の役割を併用する場合は [接続設定](../profiles/pico_io.json) の roles に同じ bridge を指定する。
