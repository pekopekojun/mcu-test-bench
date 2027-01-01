# Pico 2 で行う通信異常試験

[TP10〜14](../tp/test_faults.py) は正常 → 異常 → 正常の順で毎回 MCU の応答を判定する。Pico の送信完了だけでは合格にしない。PC の USB 往復時間は評価しない。実機での確認状況は[一覧](status.md)を参照。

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

1. PC だけで `python -m pytest -v tp/test_faults.py` を実行する。
2. [Pico セットアップ](pico_setup.md#pico-setup) に従い、[main.py](../pico/main.py) を転送する。I²C には machine.I2CTarget 対応ビルドが必要。
3. [DUT A](../dut/agent.h) の試験ビルドで ENABLE_BENCH_AGENT と ENABLE_FAULT_MONITOR を有効化し、下記のフックを実装する。製品ビルドでは無効化する。
4. 電源を切りループバック線をすべて外す。電力段と負荷を外し、3.3 V ロジック、GND 共通で接続する。診断と対象バスだけでも実行できる。
5. `python -m mtb.identify --pico COM7` で UID を確認する。[pico_faults.json](../profiles/pico_faults.json) を `profiles/faults.local.json` にコピーし、`port` と `uid` を実機に合わせる。

### 実機で SPI の2ケースだけを実行

[共通基板](../hardware/README.md)は1セットで使用できます。2セットで分担するときは1号機（A）から UART、2号機（B）から SPI を DUT に配線し、両方の GND を DUT に接続します。[pico_dual_spi.json](../profiles/pico_dual_spi.json) を別名の `profiles/dual.local.json` にコピーします。両台のポートと UID を設定し、次のコマンドの `--rig` をそのファイルに変更します。**2台用設定は `-k spi` 専用**です。`faults` が B に固定されるため、TP10・13・14 は1台用設定に戻します。

```powershell
python -m pytest -v tp/test_faults.py --rig=profiles/faults.local.json --hardware -k spi
```

-k uart、-k i2c でも個別実行できる。全配線済みの場合は -k spi を外す。判定の根拠となる要求と応答は各試験の events.jsonl に残る。

| 試験 | Pico → DUT またはバス | 観測する内容 |
|---|---|---|
| 全ケース | GP0 TX → 診断 RX、GP1 RX ← 診断 TX、115200 8N1 | UART?、SPI?、SAMPLE? を LF 終端で送受信 |
| TP10 | GP8 → 別の UART RX、115200、データ8 bit＋偶数パリティ＋停止1 bit | パリティ反転または停止ビット Low。RX はアイドル High を確保 |
| TP11・12 | GP17 → /CS、GP18 → SCK、GP19 → MOSI。DUT は SPI スレーブ、Mode 0、500 kHz、MSB first | /CS はプルアップ。16 bit 中12 bit で解除、または2バイト目の反転値不一致。MISO 不要 |
| TP13・14 | GP4 SDA、GP5 SCL、3.3 V 外部プルアップ。DUT はマスター | 7 bit アドレス 0x50、レジスタ 0x10。ほかに同じアドレスの機器を接続しない |

## 3　MCU 側で用意する処理

- board_take_uart_event と board_take_spi_event はドライバが記録した結果を排他的に読み出して消去する。受信成功は BENCH_RECEIVED と受理した先頭1バイト。未着は BENCH_NONE。診断応答は150 ms 以内に返す。記録が遅れる場合は MCU 側で上限付きの待ちを入れる。古い結果やオーバーランを成功扱いしない。
- UART は受信割り込み等で実際のパリティエラーとフレーミングエラーを区別し、破棄と復帰処理の結果を BENCH_PARITY / BENCH_FRAMING で報告する。
- SPI は /CS 立上りで受信完了バイト数を確認する。2バイト未満は BENCH_SHORT、2バイトで XOR が 0xFF 以外なら BENCH_BAD_DATA。途中のビットを破棄して再同期する。12クロックを正確に数えるには別途ロジアナ等を使う。反転値は例示用のアプリ仕様。
- SAMPLE? は board_read_register(0x50, 0x10, ...) を都度呼ぶ。アドレス NACK とタイムアウト等を区別する。0xFF を無効とする判定はサンプルの agent.c にある。製品の異常処理を検証する際は製品の読み出し・判定経路から結果を返す。
- 診断 UART が取れない MCU では別途デバッガや GPIO 等による観測経路が必要。Pico を増やしても DUT の UART は増えない。

## 4　刺激の範囲

[API](../mtb/api.py) の lab.faults を使用する。UART は1回1バイト。SPI は1〜4バイトの先頭から指定ビット数を送る。通常 SPI とピンを共用する。I²C は任意の連続レジスタ値を設定できる。i2c_address_nack() はターゲットを停止してバスを解放し、ブロック終了時に内容を保って再開する。切替はバスが空いている時に行い、停止中は別 API からレジスタを設定しない。データ途中の NACK や SDA 固着は対象外。

[Pico 2 の PIO 割当](pico_setup.md#pico-setup)を参照。USB コマンドは逐次実行する。初回は AD3 等で UART のパリティと停止位置、SPI の /CS 内の立上り数、I²C のアドレス直後の ACK ビットを実測する。複数バスの同時負荷には追加の Pico を検討する。厳密な同期には共通のハードウェアトリガが別途必要。

## CAN / CAN FD の拡張案（未実装）

- 通常の送受信、ID・データ長・値・アプリ CRC 異常、周期送信停止は [PCAN-USB FD](https://www.peak-system.com/products/hardware/external-pc-interfaces/pcan-usb-fd/) 等を [python-can](https://python-can.readthedocs.io/en/stable/interfaces/pcan.html) から使用する。独立した can ロールにして、診断結果は既存の経路で読む。まず受理 → 不正値破棄 → 正常復帰と、周期途絶 → タイムアウト → 復帰を試す。
- 自作する場合は Pico ＋ [MCP2518FD](https://www.microchip.com/en-us/product/MCP2518FD) ＋ CAN FD トランシーバの専用ノードを候補とする。PC 通信、キュー、タイムスタンプ、エラー状態の実装・検証も必要。
- CAN フレーム自体の CRC、スタッフビット等の故障注入は通常のデータ送信とは別機能。[Vector VH6501](https://www.vector.com/en/product/vh6501/) 等の妨害装置を検討する。Bus-Off 試験は DUT のエラーカウンタ、状態遷移、復帰条件まで観測する。単なる受信途絶を Bus-Off 判定に使わない。
