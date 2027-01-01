# DUT の接続と診断コマンド

DUT（試験対象のマイコン基板）を Pico 2 につなぎ、TP04 で最初の応答を確認するまでの手順です。先に [Pico 2 だけの確認](pico_setup.md#bench)を済ませてください。

**流れ**　1 DUT に診断コマンドを入れる → 2 電源を切って配線する → 3 TP04 で `PING` の応答を見る → 4 TP05・TP06 へ広げる

## 接続前の確認

- [ ] 給電を止め、単体確認のジャンパをすべて外しました。
- [ ] 接続先の電圧が 3.3 V 系で、信号の方向、基板リビジョン、回路図を確認しました。
- [ ] Pico と DUT はそれぞれ給電し、信号 GND だけを共通にします。3V3 や VBUS 同士は結びません。
- [ ] 出力同士がつながる箇所がない。通電中に配線を変えない。
- [ ] モータなどの負荷と電力段を外しました。

**この治具でできないこと**　片側だけ給電する運用には、電源断時に絶縁できるバッファなどが別に必要です。試作基板に出力を強制的に切る回路（OE インターロック）はありません。電源断試験と、負荷をつないだ無人運転は対象外です。通信が切れたときの動作は[停止時の動作](pico_maintenance.md#stop)で確認してください。

<a id="code"></a>

## 1. DUT に診断コマンドを入れる

**診断 UART** は、PC から DUT に命令を送り、結果を読むための通信路です。DUT 側に短い C コードを追加します。

1. [agent.c](../dut/agent.c) と [agent.h](../dut/agent.h) を試験用ビルドに追加し、`ENABLE_BENCH_AGENT` を定義します。製品用ビルドでは定義しません。
2. 次の3関数を、試験したいドライバを呼ぶように実装します。

| 関数 | 実装する内容 |
|---|---|
| `board_counter_clear()` | カウンタをゼロに戻します |
| `board_counter_read()` | 現在のカウントを返します |
| `board_read_register()` | I²C ドライバで1バイト読みます。レジスタ番号を送信し、Repeated START の後に読み出します。アドレスはシフト前の7 bit です。アドレス NACK とその他のエラーを区別します。I²C を使わない場合は `BENCH_IO_ERROR` を返すだけで構いません |

3. 受信した1行を `bench_command` に渡し、返された長さだけ送信します。`uart_send` は既存の送信関数に置き換えます。

```c
/* line は LF を除いた受信データ。末尾の CR はあってもよい。 */
char response[12];
size_t n = bench_command(line, length, response);
uart_send((const uint8_t *)response, n);
```

| 守ること | 理由 |
|---|---|
| 各処理は 150 ms より短い時間で必ず終える | Pico は 150 ms で応答待ちを打ち切ります |
| 受信バッファに上限を設け、長すぎる行は LF まで捨てる | バッファあふれを防ぎます |
| 割込み（ISR）で受け取った要求は、メインループなどで処理する | `bench_command` は割込み内での使用を想定していません |
| 非同期送信では、送信が終わるまで `response` を保持する | 送信中に内容が消えるのを防ぎます |

<a id="commands"></a>

### 診断コマンド

同梱の C コードは方式 A です。方式 B は、別の仕様でも試験できることを示す模擬の例です。

| 操作 | A（同梱 C 実装） | B（別仕様の模擬例） |
|---|---|---|
| 生存確認 | PING → PONG | HELLO → READY |
| 不正コマンド | BAD! → ERR | BAD! → ERROR |
| クリア | CLR → OK | C=0 → ACK |
| カウント | COUNT? → 16 | C? → C=16 |
| レジスタ読出し | RD 50 10 → A5 | READ,80,16 → D=165 |
| 未接続アドレス | RD 51 10 → NACK | READ,81,16 → NO_ACK |

[TP04～06](../tp/test_dut.py) は方式 A のコマンドを `lab.uart.query(...)` で直接送ります。製品独自の応答を使う場合は、TP のコマンドと期待値を合わせます。ログの混在、DUT からの自発送信、バイナリ通信には、別の受信処理が必要です。

<a id="dut"></a>

## 2. 配線する

括弧内は Pico 2 の物理ピン番号です。右の列は NUCLEO-G474RE（MB1367）の割当案です。

| Pico 2 | DUT の信号 | NUCLEO-G474RE での接続先 |
|---|---|---|
| GND (3) | 信号 GND | CN6-6 GND |
| GP0 (1) TX | 診断 UART の RX | CN9-1 D0、PC5 USART1_RX |
| GP1 (2) RX | 診断 UART の TX | CN9-2 D1、PC4 USART1_TX |
| GP10 (14) 出力 | カウンタ入力 | CN9-6 D5、PB4 TIM3_CH1 |
| GP11 (15) 入力 | 上のカウンタ入力端子から分岐 | D5 の DUT 側で分岐し、GP11 に戻す |
| GP4 (6) SDA | I²C SDA（TP06 だけ） | CN5-9 D14、PB9 I2C1_SDA |
| GP5 (7) SCL | I²C SCL（TP06 だけ） | CN5-10 D15、PB8 I2C1_SCL |

| 信号 | DUT 側の条件 |
|---|---|
| 診断 UART | 115200、8N1、LF 区切り。D0 / D1 が PC5 / PC4 につながり、別の送信出力とぶつからないことを確認します。未接続時に RX が High を保つよう、外付け抵抗を検討します |
| カウンタ入力 | 立上りだけを数え、分周しません。TIM3 なら External clock mode 1、TI1FP1、PSC=0、ARR=65535 などから検討します。初期化と有効化は DUT 側で行います。未接続時に Low を保つよう、外付け抵抗を検討します。PB4 は JTAG などと兼用のため注意します |
| I²C | DUT が唯一のコントローラです。3.3 V に適切にプルアップし、100 kHz から始めます。Pico は 0x50 だけに応答します。0x50 と 0x51 をほかの機器が使わない専用バスにします。アドレスは7 bit、レジスタ番号は8 bit です。実装済みプルアップとの並列値と立上りを実測します |

割込みや DMA を検証するときは、DUT の試験したいドライバを通る経路にします。

## 3. TP04 で応答を確認する

[設定ファイル](pico_setup.md#bench)の `port` と `uid` を確認し、診断 UART と GND だけを接続して実行します。

```powershell
python -m pytest -q tp/test_dut.py -k tp04 --rig=profiles/pico.local.json --hardware --reports
```

**成功の目安**　`1 passed` と表示され、`PING` → `PONG`、`BAD!` → `ERR`、`PING` → `PONG` の順に応答します。

## 4. ほかの TP へ広げる

| TP | 追加する配線 | 確認すること |
|---|---|---|
| TP05 | GP10 → カウンタ入力、DUT 側で GP11 に分岐 | 送ったパルス数と DUT の計数値が一致 |
| TP06 | GP4 SDA、GP5 SCL、プルアップ | 未接続アドレス 0x51 の後も 0x50 を読める。Pico 2 の MicroPython が `machine.I2CTarget` に対応している必要があります |

GP10 のパルスは 1～20 kHz、1～16 個、Duty 50% です。GP11 の帰還は配線の確認用です。実機での初回はオシロで波形を見て、周期とジッタは外部の計測器で測ります。

方式 A・B のコマンドと、断線・パルス欠落の模擬検査は `python -m pytest -q checks/test_protocols.py` で実行できます。

## 参照資料

[ST UM2505 §7.6.5、表15](https://www.st.com/resource/en/user_manual/um2505-getting-started-with-stm32g4-series-nucleo64-board-stmicroelectronics.pdf) ／ [ST AN4776 §2](https://www.st.com/resource/en/application_note/an4776-generalpurpose-timer-cookbook-for-stm32-microcontrollers-stmicroelectronics.pdf) ／ [DUT の版を結果に残す](pico_maintenance.md#version)
