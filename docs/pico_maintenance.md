# Pico 2 の停止時の動作・版管理・更新

通信が切れたときに出力がどうなるかを確認する人と、`pico/main.py` を変更する人のための資料です。

<a id="stop"></a>

## 停止時の動作

**以下は実機未確認です。負荷の非常停止には使えません。** 負荷をつなぐ場合は、独立した停止回路を用意してください。

| 起きたこと | Pico 2 の出力 | 時間の目安 |
|---|---|---|
| TP が終了した（失敗を含む） | PC が出力解除（release）を送り、端子を入力に戻します | すぐ |
| PC のプロセスが落ちた、USB 通信が切れた | Pico が自分で出力を解除します | 最後の命令が終わってから 30 秒 |
| 長い命令の処理中に切れた | 命令を終えてから上の 30 秒を数えます | シーケンスは最長 20.48 秒なので、合計で約 50 秒 |
| 試験の処理だけが固まった | **出力は残ります。** 生存確認が続くためです | [制限時間](#timeout)を指定した場合だけ解除を要求します |
| Pico の FW が固まった、USB 書込みが止まった | **対応できません** | 電源を切ってください |

- PC は待機中も約 5 秒ごとに生存確認を送ります。シーケンスの実行中は、終わるまで送信を待ちます。
- Pico 2 を USB だけで給電している場合は、ケーブルを抜くと電源も切れます。
- 途中まで届いた命令では、30 秒の計測を延長しません。解除された後に再開するには、再接続が必要です。
- 初回は負荷を外し、Pico に別の電源から給電した状態で、USB 切断と PC プロセスの強制終了を別々に試します。PWM・GPIO・仮想周辺が解除されるまでの時間を実測してください。

<a id="timeout"></a>

## 無人試験に制限時間を付ける

既定では無効です。**負荷をつながない無人試験**では、TP ごとに秒数を正の整数で指定します。300 秒は例です。

```python
import pytest

@pytest.mark.pico_timeout(300)
@tp.case(...)
def test_example(lab):
    ...
```

| 項目 | 動作 |
|---|---|
| 計測する範囲 | 接続完了から、FW 書込み、初期化、試験、終了時の再開処理まで。繰り返しやデバッガでの停止中も進みます |
| 期限を過ぎたとき | 全 Pico の生存確認を止めて再出力を禁止し、`events.jsonl` に ERROR（watchdog）を記録して、出力解除を要求します。実行中の命令は終わるまで待ちます |
| 試験の処理が戻らないとき | pytest の終了とレポート作成は保留になります |
| 対象外 | 電源や AWG など Pico 以外の機器。PC のプロセス全体の停止や通信障害では、この処理も保証できません |

<a id="version"></a>

## FW の版を結果に残す

| 対象 | 確認方法 | 合わないとき |
|---|---|---|
| Pico 2 | 接続のたびに、PC 側が期待する版（現在 2.1.0）と照合します。UID と版は `environment.json` とレポートの「実行環境」に残ります | 試験を中止します。PC と Pico の `main.py` を同時に更新してください |
| DUT | `--dut` の JSON に `"read_dut_version": true` を書いた場合だけ、各 TP の前に `VERSION?` を送ります。書込み・リセット・待機の後に照会します | 未設定の `unknown` や形式が違う応答では、試験を中止します |

DUT 側は、[agent.c](../dut/agent.c) のビルド時に `BENCH_FW_ID` を文字列で定義します（例 `"a1b2c3d"`）です。使える文字は英数字・ピリオド・ハイフン・下線の 1～8 文字です。応答は `V:` と ID、改行です。

<a id="update"></a>

## main.py を変更したときの手順

1. `pico/main.py` の `FW_VERSION` と `mtb/bench.py` の `PICO_FW` を、新しい同じ版にします。
2. `python -m pytest -q checks/test_pico_revision.py` を実行し、表示された SHA-256 を新しい版とともに `checks/test_pico_revision.py` の `REVISIONS` へ追記します。既存の版は上書きしません。
3. 同じ検査をもう一度実行し、合格したら PC と Pico の両方を更新します。

SHA-256 は UTF-8 の改行を LF にそろえて計算します。CI は変更前の版とも比較します。

<a id="sequence"></a>

## 最大長のシーケンスを確認する

**実機では未測定です。次の例は実機の GP12～15 を駆動します。**

シーケンスの送信には制限時間があります。2,048 バイトごとに 1 秒で、端数は切り上げます。最大の約 11 KB なら 6 秒です。応答待ちの 25 秒は別に数えます。送信が途中までで終わった場合はエラーになります。

1. DUT と負荷を外し、GP12～15 に何もつながない状態にします。
2. `profiles/pico_io.json` を `profiles/pico_io.local.json` にコピーし、`port` と `uid` を合わせます。
3. 次を実行し、3回とも応答まで完了することと、`write_s` と `timeout_s` の差を記録します。
4. 送信の途中で切断したときに出力が解除されるまでの時間は、別にオシロで測ります。

`write_s` は PC の書込み呼び出しにかかった時間です。Pico が受信を終えた時間とは異なります。

```python
import json
from pathlib import Path
from mtb import connect

rig = json.loads(Path("profiles/pico_io.local.json").read_text(encoding="utf-8"))
def observe(event):
    if "usb" in event:
        print(event["usb"])

with connect(rig, hardware=True, log=observe) as lab:
    for _ in range(3):
        with lab.sequence() as seq:
            for pin in (12, 13, 14, 15):
                seq.high(pin)
            for _ in range(1024):
                seq.wait_us(20000)
        seq.run()
```

<a id="pio"></a>

## PIO の割当

PIO は Pico 2 のプログラム可能な入出力回路です。`main.py` を変更するときに参照します。

| PIO | SM（通し番号） | 用途 |
|---|---|---|
| PIO0 | 1、2 | UART・SPI 異常送信 |
| PIO1 | 4、5、6 | DMA シーケンス・単発パルス・GP10 帰還付きパルス |
| PIO2 | 8、9 | AB／Hall・SPI スレーブ |

仮想周辺の各モードは同時に使えません。
