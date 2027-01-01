# Pico 2 の初期設定と DUT の接続

[通信試験](Instrument_Manual.md#pico) ／ [GPIO・ADC・PWM](pico_io.md) ／ [仮想周辺](advanced.md#virtual) ／ [Pico 本体のソース](../pico/main.py)

<a id="pico-setup"></a>

[PC の準備](../README.md#start)を済ませ、次の順で進めます。DUT は試験対象の MCU ボードです。

| 目的 | 進む先 | 必要な接続 |
|---|---|---|
| まず Pico 2 だけで試す | 下の転送手順 → [TP07](Instrument_Manual.md#pico) | GP19 と GP16 を短絡 |
| 入出力を確かめる | 転送 → [TP17](pico_io.md) | GP20 を GP21 と GP26 に分岐 |
| MCU と通信する | 転送 → [DUT の準備](#dut) → [TP04～06](Instrument_Manual.md#pico) | 診断 UART と試験対象の信号 |
| 通信異常を注入する | 転送 → [TP10～14](faults.md) | 診断 UART と対象バス。UART 異常用の RX は別端子 |

## 1. MicroPython と試験用プログラムの転送

**3.3 V 系の試験用。** 実機での確認状況は[一覧](status.md)を参照。 まず DUT、負荷、電力段を外す。試験用の Pico 2 無印に [公式 Arm 版 MicroPython](https://micropython.org/download/RPI_PICO2/)（v1.27.0 を基準）を用意する。

1. MicroPython が未導入なら、BOOTSEL を押しながら USB 接続し、表示されたドライブに上記の UF2 をコピーします。再起動を待ちます。
2. シリアル端末を閉じ、次のコマンドでポートを確認します。

```powershell
python -m pip install mpremote
python -m serial.tools.list_ports -v
```

3. 以下の `COM7` を実際のポートに変更します。1行目で `RPI_PICO2` と PIO・DMA が表示されたら、2行目で [main.py](../pico/main.py) を転送します。**Pico 2 内の同名ファイルは上書きされます。**

```powershell
python -m mpremote connect COM7 exec "import sys,rp2; print(sys.implementation._build, rp2.PIO(2), rp2.DMA)"
python -m mpremote connect COM7 fs cp pico/main.py :main.py
```

4. USB を抜き、[試験別の配線](instruments.md)を確認します。再接続すると `main.py` が起動します。

```powershell
python -m mtb.identify --pico COM7
```

| 確認項目 | 期待する表示・設定先 |
|---|---|
| `api` / `build` | `2` / `RPI_PICO2` |
| `uid` | [機器設定](rig.md#pico)の `devices.bridge.uid` に転記。`port` にも同じ COM 番号を指定 |
| `target_i2c` | I²C 試験には `True` が必要。`False` なら `roles` から `i2c_device` を削除し、I²C 試験を除外 |

<a id="e9"></a>
### Pico 2 のチップ版（RP2350 A2 のエラッタ E9）

初期版 A2 は、入力に設定した端子の電圧が Low と High の中間にあると最大約 120 µA の漏れ電流が流れる。弱いプルダウンでは約 2 V で止まり、Low にならないことがある。**A4 で修正済み。** チップ上面の刻印で版を確認し、新規購入は A4 を選ぶ。[Raspberry Pi の説明](https://www.raspberrypi.com/news/rp2350-a4/)

| A2 を使う場合 | 対処 |
|---|---|
| アイドル Low を外付け抵抗で保つ線（GP11 の帰還、DUT のタイマ入力など） | 8.2 kΩ 以下でプルダウンする。Pico の内蔵プルダウンに頼らない |
| 終了後や hiz で入力に戻した線 | DUT 側のプルダウンも 8.2 kΩ 以下か確認し、実電圧を測る |
| 未接続の入力 | 読み値を「断線なし」の根拠にしない |

### PIO の割当（実装を確認するとき）

| PIO | SM（通し番号） | 用途 |
|---|---|---|
| PIO0 | 1、2 | UART・SPI 異常送信 |
| PIO1 | 4、5、6 | DMA シーケンス・単発パルス・GP10 帰還付きパルス |
| PIO2 | 8、9 | AB／Hall・SPI スレーブ |

仮想周辺の各モードは排他。

<a id="dut"></a>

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

[agent.c](../dut/agent.c) と [agent.h](../dut/agent.h) が診断コマンド A の実装例です。試験ビルドだけ ENABLE_BENCH_AGENT を定義し、以下の3関数を用意する。I²C 未使用時は board_read_register に BENCH_IO_ERROR を返すスタブを用意できる。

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

[TP04～06](../tp/test_dut.py) は `lab.uart.query(...)` で A 方式のコマンドを直接送ります。製品独自の応答を使う場合は TP のコマンドと期待値を合わせます。ログ混在・自発送信・バイナリ通信には別の受信処理が必要です。

[TP04 の実行手順](Instrument_Manual.md#pico)に戻り、まず `PING` の応答を確認します。GP10 のパルス生成は 1～20 kHz、1～16 個、Duty 50% です。GP11 の帰還は配線確認用です。周期・ジッタは外部計測器で測ります。

<a id="bench"></a>

## 3. 任意の個別試験（tests/）

通常の統合試験は [tp/](../tp/) を使います。ここでは [tests/](../tests/) の個別試験を扱います。個別試験では `--bench` と `--port` で機器を選び、`--rig` や `--reports` は使いません。

| PC だけで確認する内容 | コマンド |
|---|---|
| 診断コマンド A / B の模擬 | `python -m pytest -q --bench=sim-a` または `--bench=sim-b` |
| 異常検出の確認（意図的に失敗） | 上記に `--inject=lost-edge` または `--inject=open-wire` を追加 |
| フレームワークの検証 | `python -m pytest -q checks` |

### Pico 2 単体でループバックを確認（pico-loop）

**`--bench=pico-*` は `--hardware` なしで実機を操作します。** 電源を外し、下表の3組だけをつなぐ。再接続すると main.py が自動実行される。GP は GPIO 番号。括弧内が Pico ヘッダの物理ピン番号。

| 機能 | 接続 |
|---|---|
| UART0 | GP0 (1) と GP1 (2) |
| パルス | GP10 (14) と GP11 (15) |
| SPI0 | GP19 (25) と GP16 (21) |

```powershell
python -m pytest -q --bench=pico-loop --port=COM7
```

Linux の例は `--port=/dev/ttyACM0`。SPI は Pico がコントローラ、モード0、500 kHz 要求、8 bit、MSB first。GP17 (22) が CS、GP18 (24) が SCK。単体試験で確認するのは送受信データのみ。I²C の自己試験は含まない。

### DUT を使う個別試験

**以下も実機を操作します。** 給電を止め、上の3組のジャンパをすべて外してから [DUT 配線](#dut) に切り替えます。A 方式の例です。個別試験のプロトコル変換は [bench.py](../bench.py) の `Dut` が担当します。

| 接続済みの信号 | 実行コマンド |
|---|---|
| 診断 UART のみ | `python -m pytest -q --bench=pico-a --port=COM7 -k uart` |
| 診断 UART ＋ パルス出力・帰還 | `python -m pytest -q --bench=pico-a --port=COM7` |
| 上記 ＋ I²C | `python -m pytest -q --bench=pico-a --port=COM7 --i2c --junitxml=artifacts/pico-a.xml` |

## 参照資料

- [ST UM2505 §7.6.5、表15](https://www.st.com/resource/en/user_manual/um2505-getting-started-with-stm32g4-series-nucleo64-board-stmicroelectronics.pdf) ／ [ST AN4776 §2](https://www.st.com/resource/en/application_note/an4776-generalpurpose-timer-cookbook-for-stm32-microcontrollers-stmicroelectronics.pdf)
- [Pico pinout](https://pip-assets.raspberrypi.com/categories/1005-raspberry-pi-pico-2/documents/RP-008301-DS-1-Pico-2-Pinout.pdf) ／ [MicroPython RP2](https://docs.micropython.org/en/v1.27.0/rp2/quickref.html) ／ [I2CTarget](https://docs.micropython.org/en/v1.27.0/library/machine.I2CTarget.html) ／ [StateMachine](https://docs.micropython.org/en/v1.27.0/library/rp2.StateMachine.html)

## 接続監視と版の記録

PC と Pico の main.py は同時に更新します。接続時に FW 版 2.1.0 を照合し、不一致なら試験を中止します。Pico の UID と版は TP の environment.json とレポートの「実行環境」に残ります。

- PC は USB 通信を直列化し、待機中も約 5 秒ごとに生存確認を送ります。最長 20.48 秒のシーケンス中は送信を待ちます。
- Pico は命令完了後 30 秒間、有効な命令を受けないと release を呼びます。途中まで届いた行では延長しません。再開には再接続が必要です。
- 処理中に切断した場合は処理の残り時間もかかります。USB 書き込みの停止や FW のハングには対応できません。外部の非常停止回路が必要です。負荷を外し、別給電での USB 切断と PC プロセス強制終了を個別に試し、PWM・GPIO・仮想周辺の解放時間を実測してください。実機未確認です。

DUT が診断コマンド VERSION? に対応する場合だけ、--dut の JSON に `"read_dut_version": true` を指定します。書込みやリセット、待機の後、各 TP の開始前に UART で照会します。dut/agent.c のビルド時に BENCH_FW_ID を文字列（例 `"a1b2c3d"`）で定義します。英数字・ピリオド・ハイフン・下線の 1～8 文字です。応答は V: と ID、改行です。未設定の unknown や形式不正では試験を中止します。既定では照会しません。
