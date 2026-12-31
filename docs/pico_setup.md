# Pico 2 の初期設定と DUT の接続

[通信試験](Instrument_Manual.md#pico) ／ [GPIO・ADC・PWM](pico_io.md) ／ [仮想周辺](advanced.md) ／ [Pico 本体のソース](../pico/main.py)

<a id="pico-setup"></a>

## 1. MicroPython の転送

**3.3 V 系の試験用。実機未確認。** まず DUT、負荷、電力段を外す。試験用の Pico 2 無印に [公式 Arm 版 MicroPython](https://micropython.org/download/RPI_PICO2/)（v1.27.0 を基準）を用意する。初代、2 W、RISC-V 版は対象外。別機器の CMSIS-DAP プローブにはこの制限は適用しない。

**旧版からの移行**　PC と main.py は同じ版に揃える。既存 main.py を上書きするので必要なファイルを退避する。profiles/ の driver 名は pico のまま。COM7 は例。ポートを占有するシリアル端末を閉じる。

```powershell
python -m pip install mpremote
python -m serial.tools.list_ports -v
python -m mpremote connect COM7 exec "import sys,rp2; print(sys.implementation._build, rp2.PIO(2), rp2.DMA)"
# RPI_PICO2 と PIO・DMA が表示されることを確認してから転送
python -m mpremote connect COM7 fs cp pico/main.py :main.py
```

USB を抜き、[試験別の配線](instruments.md)を確認する。再接続すると main.py が自動起動する。`python -m hil.identify --pico COM7` で api が 2、build が RPI_PICO2 であることを確認する。uid を設定ファイルに転記する。

| PIO | SM（通し番号） | 用途 |
|---|---|---|
| PIO0 | 1、2 | UART・SPI 異常送信 |
| PIO1 | 4、5、6 | DMA シーケンス・単発パルス・GP10 帰還付きパルス |
| PIO2 | 8、9 | AB／Hall・SPI スレーブ |

端子割当は従来と同じ。仮想周辺の各モードは排他。

### 任意の単体確認（従来の --bench）

**`--bench=pico-*` は --hardware なしで実機を操作する。** 電源を外し、下表の3組だけをつなぐ。再接続すると main.py が自動実行される。GP は GPIO 番号。括弧内が Pico ヘッダの物理ピン番号。

| 機能 | 接続 |
|---|---|
| UART0 | GP0 (1) と GP1 (2) |
| パルス | GP10 (14) と GP11 (15) |
| SPI0 | GP19 (25) と GP16 (21) |

```powershell
python -m pytest -q --bench=pico-loop --port=COM7
```

Linux の例は `--port=/dev/ttyACM0`。SPI は Pico がコントローラ、モード0、500 kHz 要求、8 bit、MSB first。GP17 (22) が CS、GP18 (24) が SCK。単体試験で確認するのは送受信データのみ。I²C の自己試験は含まない。

## 2. DUT に接続する

電源を切って単体試験のジャンパをすべて外す。接続先の電圧・方向・基板リビジョン・回路図を確認する。Pico と DUT はそれぞれ給電し、信号 GND を共通化する。3V3 や VBUS 同士は結ばない。片側のみ通電する運用には電源断時に絶縁できるバッファ等が必要。試作には OE インターロックや通信断監視はない。電源断試験・無人運転は対象外。

| Pico | DUT 共通信号 | NUCLEO-G474RE（MB1367）での割当案 |
|---|---|---|
| GND (3) | 信号 GND | CN6-6 GND |
| GP0 (1) TX | DUT RX | CN9-1 D0、PC5 USART1_RX |
| GP1 (2) RX | DUT TX | CN9-2 D1、PC4 USART1_TX |
| GP10 (14) 出力 | カウンタ入力 | CN9-6 D5、PB4 TIM3_CH1 |
| GP11 (15) 入力 | DUT の上記入力端子から分岐 | D5 の DUT 側で分岐し、GP11 に戻す |
| GP4 (6) SDA | I²C SDA、オプション | CN5-9 D14、PB9 I2C1_SDA |
| GP5 (7) SCL | I²C SCL、オプション | CN5-10 D15、PB8 I2C1_SCL |

- UART は 115200、8N1、LF 区切り。D0 / D1 が PC5 / PC4 に接続され、別の送信出力と競合しないことを確認。PB4 は入力で使用し JTAG 等との共用に注意。開放時は UART RX をアイドル High、D5 を Low に保つ外付けバイアスを検討する。
- カウンタは立上りのみ、分周なし。TIM3 の場合は External clock mode 1、TI1FP1、PSC=0、ARR=65535 などから検討。初期化と有効化は DUT 側。割り込み、DMA の検証時は DUT の被試験ドライバを経由する。
- I²C は DUT が唯一のコントローラ。まず 100 kHz で 3.3 V に適切にプルアップし、0x50、0x51 が他の機器に未使用の専用バスで行う。実装済みプルアップの並列合成と立上りを実測する。Pico は 0x50 のみ応答。7 bit アドレスと 8 bit レジスタを使用する。
- 通電中に出力同士を接続しない。実機での初回確認はオシロで波形を確認する。試験終了時には通常 release が動くが、USB 切断・強制終了時の出力解除は保証しない。

### DUT の試験用 C コード

A 方式の例が dut/agent.c と dut/agent.h。試験ビルドだけ ENABLE_BENCH_AGENT を定義し、以下の3関数を用意する。I²C 未使用時は board_read_register に BENCH_IO_ERROR を返すスタブを用意できる。

- board_counter_clear() でカウンタをゼロクリアする。
- board_counter_read() で現在のカウントを返す。
- board_read_register() で被試験 I²C ドライバを呼ぶ。引数はシフト前の7 bit アドレス。レジスタ番号送信、Repeated START、1 byte 読出し。アドレス NACK とその他エラーを区別する。処理は 150 ms の応答待ちより短い上限を設ける。

UART の受信バッファは容量制限を設け、過長行を LF まで破棄する。ISR で受け取った要求はメインループ等で処理する。以下の uart_send は既存の送信関数に置換する。非同期送信では送信完了までバッファの寿命を確保する。

```c
/* line は LF を除いた受信データ。末尾の CR はあってもよい。 */
char response[12];
size_t n = bench_command(line, length, response);
uart_send((const uint8_t *)response, n);
```

| 操作 | A（同梱 C 実装） | B（別仕様の模擬例） |
|---|---|---|
| 生存確認 | PING → PONG | HELLO → READY |
| 不正コマンド | BAD! → ERR | BAD! → ERROR |
| クリア | CLR → OK | C=0 → ACK |
| カウント | COUNT? → 16 | C? → C=16 |
| レジスタ読出し | RD 50 10 → A5 | READ,80,16 → D=165 |
| 未接続アドレス | RD 51 10 → NACK | READ,81,16 → NO_ACK |

実製品のプロトコルに合わせる場合は bench.py の Dut を差し替える。現状は単一要求に対する ASCII 1行応答を前提とし、ログ混在・自発送信・バイナリプロトコルには別の通信処理が必要。テスト用 UART 経由で被試験 UART 自体を壊す試験は、別 UART 等の制御経路を用意してから行う。

```powershell
python -m pytest -q --bench=pico-a --port=COM7 -k uart
python -m pytest -q --bench=pico-a --port=COM7
python -m pytest -q --bench=pico-a --port=COM7 --i2c --junitxml=artifacts/pico-a.xml
```

## 3. 動作確認

- 通常は `python -m pytest -v tp --reports` で模擬試験を実行する。
- 従来の [tests/](../tests/) は `python -m pytest -q --bench=sim-a` または sim-b。異常注入は --inject=lost-edge / open-wire。実機例は上記を参照。
- [PIO のパルス生成](../pico/main.py)は 1～20 kHz、1～16 個、Duty 50%。GP11 の帰還は配線確認用。周波数やジッタは外部機器で測定する。
- [ホスト検証](../checks/)では `python -m pytest -q checks` を使う。模擬試験の結果は実機での動作保証を含まない。

## 参照資料

- [ST UM2505 §7.6.5、表15](https://www.st.com/resource/en/user_manual/um2505-getting-started-with-stm32g4-series-nucleo64-board-stmicroelectronics.pdf) ／ [ST AN4776 §2](https://www.st.com/resource/en/application_note/an4776-generalpurpose-timer-cookbook-for-stm32-microcontrollers-stmicroelectronics.pdf)
- [Pico pinout](https://pip-assets.raspberrypi.com/categories/1005-raspberry-pi-pico-2/documents/RP-008301-DS-1-Pico-2-Pinout.pdf) ／ [MicroPython RP2](https://docs.micropython.org/en/v1.27.0/rp2/quickref.html) ／ [I2CTarget](https://docs.micropython.org/en/v1.27.0/library/machine.I2CTarget.html) ／ [StateMachine](https://docs.micropython.org/en/v1.27.0/library/rp2.StateMachine.html)
