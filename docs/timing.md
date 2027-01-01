# 波形の時間測定

[応答時間](#timing) ／ [周期と幅](#period) ／ [相補 PWM](#pwm)

AD3 か Logic 8 で複数の信号を同時に取り込み、信号どうしの時間を測ります。**PC と USB の往復時間は使いません。** 時間の刻みは、ロジアナのサンプル間隔です。Python 例は [TP 関数内](tp_authoring.md)の抜粋です。

<a id="timing"></a>

## 1　応答時間を測る

`--dut` で渡す JSON の `signals` に入力と応答を登録します。D2 に入力、D3 に応答をつないだ場合の例です。

```json
{"signals": {"IRQ_INPUT": 2, "IRQ_OUTPUT": 3}}
```

```python
pair = lab.logic.capture(signals=["IRQ_INPUT", "IRQ_OUTPUT"])
pair.save(evidence_dir, "latency", caption="割込み入力から応答まで")
result = pair.measure_delay("IRQ_INPUT", "IRQ_OUTPUT", repeat=100)
tp.expect_range(actual=result.max_ns, minimum=0, maximum=5000, unit="ns", description="最大応答時間")
```

- 例の 5000 ns（5 µs）は仮の仕様値です。DUT の割込み処理で応答ピンを立ち上げます。GPIO 操作時間も含みます。
- repeat は、1回の取得に必要な最小のペア数です。両信号の立上りを順番に照合し、全ペアを集計します。
- 取得範囲の端で切れた応答や、信号の欠落で対応が崩れた場合はエラーです。
- 両方の信号が同時に欠落すると検出できません。送った刺激の回数とも照合します。
- `lab.logic.measure_delay(trigger="IRQ_INPUT", response="IRQ_OUTPUT", repeat=100)` で、取得と集計をまとめられます。

<a id="period"></a>

## 2　周期と幅を測る

取得した `pair` から、次の測定ができます。**時間の単位は、すべて ns です。**

| 関数 | 測定内容 | 結果 |
|---|---|---|
| `pair.measure_delay("A", "B")` | 刺激 A の立上りから応答 B の立上りまで。A と B の数が合わないとエラー | 統計 |
| `pair.measure_period("A")` | 立上りの周期 | 統計 |
| `pair.measure_width("A", high=True)` | High 幅。`high=False` で Low 幅 | 統計 |
| `pair.delays_ns("A", "B")` | 連続して動く信号で、A の立上りから B の次の立上りまで。端で切れた分は除く | 全データの配列 |
| `pair.deadtimes_ns("A", "B")` | A の立下りから B の立上りまで。逆方向は引数を交換 | 全データの配列 |
| `pair.phase_deg("A", "B")` | 同じ周期の信号間の平均遅れ角 | 角度（度） |

統計では、次の値を使えます。

| 項目 | 内容 |
|---|---|
| `count` | 測定できた個数 |
| `min_ns`・`max_ns`・`mean_ns` | 最小、最大、平均 |
| `std_ns` | 母標準偏差 |
| `jitter_ns` | 最大－最小。**1個しか測れなかったときは 0 になる**ため、`count` も確認 |

<a id="pwm"></a>

## 3　相補 PWM を同時に取得する

[TP16](../tp/test_complementary.py) はアクティブ High の 20 kHz 相補 PWM が対象です。電力段を外し、上側を D2、下側を D3、GND を共通接続します。入力定格と論理レベルを事前に確認します。端子を変える場合は [信号名設定](../targets/pwm.json) をコピーし、signals を編集します。

| 使用する機器 | 初回の準備 |
|---|---|
| AD3 | [ad3_pwm.json](../profiles/ad3_pwm.json) を `profiles/ad3_pwm.local.json` にコピーし、[serial](rig.md#ad3) を設定 |
| Logic 8 | [Logic 2 の準備と TP16 実行手順](logic8.md)を参照。設定は `profiles/logic8_pwm.local.json` |

AD3 で実行する場合は次のコマンドを使います。

```powershell
python -m pytest -v tp/test_complementary.py --hardware --rig profiles/ad3_pwm.local.json --dut targets/pwm.json --reports
```

`targets/pwm.json` は信号名の設定だけを含みます。FW も同時に書き込む場合は、機器設定に `debug` プローブを追加し、[書込み用の設定](debug.md#flash)に `signals` を含めます。

TP 内での取得・保存例です。

```python
pair = lab.logic.capture(signals=["PWM_U", "PWM_UN"])
pair.save(evidence_dir, "pwm_pair", caption="上下アームの相補PWM")
```

デッドタイムは `pair.deadtimes_ns("PWM_U", "PWM_UN")` で測ります。ほかの測定は[周期と幅](#period)の表を参照してください。

TP16 の設定例は 950～1050 ns、サンプル間隔 50 ns 以下です。両方向の最短・最長を判定し、同時 High は DUT の不合格（FAIL）、交互に切り替わらない波形は観測不成立（ERROR）とします。測定窓外やサンプル間の重なりは判定できません。閾値と時間分解能は対象仕様に合わせます。
