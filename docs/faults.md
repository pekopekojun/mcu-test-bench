# Pico 2 で行う通信異常試験

[TP10〜14](../tp/test_faults.py) は正常 → 異常 → 正常の順で毎回 MCU の応答を判定します。Pico の送信完了だけでは合格にしません。PC の USB 往復時間は評価しません。実機での確認状況は[一覧](status.md)を参照してください。

## 1　異常と期待応答を選ぶ

下表は [DUT のサンプル実装](../dut/agent.c) が診断 UART に返す文字列です。各行を左から順に確認します。

| TP | 対象・異常の与え方 | 正常時 | 異常時 | 復帰後 |
|---|---|---|---|---|
| TP10 | UART のパリティを反転 | `OK:55` | `PARITY` | `OK:A7` |
| TP10 | UART の停止ビットを Low に固定 | `OK:55` | `FRAMING` | `OK:A7` |
| TP11 | SPI の CS を16クロック中12クロックで解除 | `OK:A5` | `SHORT` | `OK:12` |
| TP12 | SPI の反転データを 0x5A から 0x5B に変更 | `OK:A5` | `BAD_DATA` | `OK:34` |
| TP13 | I²C のレジスタ値に予約値 0xFF を設定 | `OK:25` | `INVALID` | `OK:37` |
| TP14 | I²C のアドレスに応答しない | `OK:42` | `NACK` | `OK:42` |

TP10 は異常の種類ごとに独立した2ケースです。TP12 の反転規則と TP13 の予約値はサンプル固有の仕様です。

## 2　PC で模擬実行した後、実機を準備する

1. PC だけで `python -m pytest -v tp/test_faults.py` を実行します。
2. [Pico セットアップ](pico_setup.md#pico-setup) に従い、[main.py](../pico/main.py) を転送します。I²C には machine.I2CTarget 対応ビルドが必要です。
3. [DUT A](../dut/agent.h) の試験ビルドで ENABLE_BENCH_AGENT と ENABLE_FAULT_MONITOR を有効化し、下記のフックを実装します。製品ビルドでは無効化します。
4. 電源を切りループバック線をすべて外します。電力段と負荷を外し、3.3 V ロジック、GND 共通で接続します。診断と対象バスだけでも実行できます。
5. `python -m mtb.identify --pico COM7` で UID を確認します。[pico_faults.json](../profiles/pico_faults.json) を `profiles/faults.local.json` にコピーし、`port` と `uid` を実機に合わせます。

### 実機で SPI の2ケースだけを実行

[共通基板](../hardware/README.md)は1セットで足ります。

```powershell
python -m pytest -v tp/test_faults.py --rig=profiles/faults.local.json --hardware -k spi
```

`-k uart`、`-k i2c` でも個別に実行できます。全部の配線が済んでいれば `-k spi` を外します。判定の根拠となる要求と応答は、各試験の `events.jsonl` に残ります。

**治具を2セットに分ける場合**

1. 1号機（A）から UART、2号機（B）から SPI を DUT に配線し、両方の GND を DUT に接続します。
2. [pico_dual_spi.json](../profiles/pico_dual_spi.json) を `profiles/dual.local.json` にコピーし、両方の COM 番号と UID を書きます。
3. 上のコマンドの `--rig` を、このファイルに変えて実行します。

**2台用の設定は `-k spi` 専用**です。異常注入の役割が B に固定されるため、TP10・13・14 は1台用の設定に戻します。

| 試験 | Pico → DUT またはバス | 観測する内容 |
|---|---|---|
| 全ケース | GP0 TX → 診断 RX、GP1 RX ← 診断 TX、115200 8N1 | UART?、SPI?、SAMPLE? を LF 終端で送受信 |
| TP10 | GP8 → 別の UART RX、115200、データ8 bit＋偶数パリティ＋停止1 bit | パリティ反転または停止ビット Low。RX はアイドル High を確保 |
| TP11・12 | GP17 → /CS、GP18 → SCK、GP19 → MOSI。DUT は SPI スレーブ、Mode 0、500 kHz、MSB first | /CS はプルアップ。16 bit 中12 bit で解除、または2バイト目の反転値不一致。MISO 不要 |
| TP13・14 | GP4 SDA、GP5 SCL、3.3 V 外部プルアップ。DUT はマスター | 7 bit アドレス 0x50、レジスタ 0x10。ほかに同じアドレスの機器を接続しない |

## 3　MCU 側で用意する処理

[agent.h](../dut/agent.h) の次の関数を、試験したいドライバにつなぎます。

| 関数 | 実装する内容 |
|---|---|
| `board_take_uart_event` | 受信割込みなどで、実際のパリティエラーとフレーミングエラーを区別します。データの破棄と復帰処理の結果を返します |
| `board_take_spi_event` | /CS の立上りで、受信が完了したバイト数を確認します。途中のビットは捨てて再同期します |
| `board_read_register` | `SAMPLE?` を受けるたびに `(0x50, 0x10, ...)` で呼ばれます。アドレス NACK と、タイムアウトなどの他のエラーを区別します |

返す値は次のとおりです。

| 状態 | UART | SPI |
|---|---|---|
| まだ受信していない | `BENCH_NONE` | `BENCH_NONE` |
| 正しく受信した | `BENCH_RECEIVED` と、受理した先頭1バイト | 同左 |
| 異常 | `BENCH_PARITY` ／ `BENCH_FRAMING` | 2バイト未満は `BENCH_SHORT`、2バイトで XOR が 0xFF 以外なら `BENCH_BAD_DATA` |

**共通の決まり**

- 結果は排他的に読み出し、読んだら消去します。古い結果やオーバーランを成功として扱いません。
- 診断の応答は 150 ms 以内に返します。記録が遅れる場合は、MCU 側で上限付きの待ちを入れます。
- 12クロックを正確に数えるには、ロジアナなどが別に必要です。
- SPI の反転値と、0xFF を無効とする判定は、[agent.c](../dut/agent.c) の例です。製品の異常処理を検証するときは、製品の読み出し・判定経路から結果を返します。
- 診断 UART が取れない MCU では、デバッガや GPIO などで結果を読む経路が別に必要です。Pico を増やしても DUT の UART は増えません。

## 4　刺激の範囲

TP では `lab.faults` を使います。[API 定義](../mtb/api.py)

| 対象 | できること | 制約 |
|---|---|---|
| UART | 1回に1バイト送信 | — |
| SPI | 1〜4バイトの先頭から、指定したビット数だけ送信 | 通常の SPI とピンを共用します |
| I²C レジスタ | 任意の連続したレジスタ値を設定 | 停止中は、別の API からレジスタを設定しません |
| I²C アドレス NACK | `i2c_address_nack()` のブロックの間だけ応答を止めてバスを解放。終了時に内容を保って再開 | 切替はバスが空いているときに行います |

データ途中の NACK と SDA 固着は対象外です。USB のコマンドは1つずつ実行します。

**初回に AD3 などで実測するもの**　UART のパリティと停止位置、SPI の /CS 内の立上り数、I²C のアドレス直後の ACK ビット。

複数のバスに同時に負荷をかける場合は、Pico の追加を検討します。厳密な同期には、共通のハードウェアトリガが別に必要です。[PIO の割当](pico_maintenance.md#pio)

<a id="can"></a>

## CAN / CAN FD の拡張案（未実装）

- 通常の送受信、ID・データ長・値・アプリ CRC 異常、周期送信停止は [PCAN-USB FD](https://www.peak-system.com/products/hardware/external-pc-interfaces/pcan-usb-fd/) 等を [python-can](https://python-can.readthedocs.io/en/stable/interfaces/pcan.html) から使用します。独立した `can` という役割にして、診断結果は既存の経路で読みます。まず受理 → 不正値破棄 → 正常復帰と、周期途絶 → タイムアウト → 復帰を試します。
- 自作する場合は Pico ＋ [MCP2518FD](https://www.microchip.com/en-us/product/MCP2518FD) ＋ CAN FD トランシーバの専用ノードを候補とします。PC 通信、キュー、タイムスタンプ、エラー状態の実装・検証も必要です。
- CAN フレーム自体の CRC、スタッフビット等の故障注入は通常のデータ送信とは別機能です。[Vector VH6501](https://www.vector.com/en/product/vh6501/) 等の妨害装置を検討します。Bus-Off 試験は DUT のエラーカウンタ、状態遷移、復帰条件まで観測します。単なる受信途絶を Bus-Off 判定に使いません。
