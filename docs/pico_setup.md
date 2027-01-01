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

## 3. Pico 2 のループバック試験

電源を外し、DUT を切り離して次の3組だけを接続します。括弧内は物理ピン番号です。

| 機能 | 接続 |
|---|---|
| UART0 | GP0 (1) と GP1 (2) |
| パルス | GP10 (14) と GP11 (15) |
| SPI0 | GP19 (25) と GP16 (21) |

[Pico 設定例](../profiles/pico.json) を profiles/pico.local.json にコピーし、port と uid を実機に合わせます。ループバック用には roles から i2c_device を外します。

```powershell
python -m pytest -q tp/test_spi.py --rig=profiles/pico.local.json --hardware --reports
python -m pytest -q tp/test_loopback.py --rig=profiles/pico.local.json --hardware --reports
```

実機では配線の取り違えを防ぐため、1回につき1ファイルを実行します。TP07 は SPI、TP19 は UART、TP20 はパルス帰還です。SPI はモード0、500 kHz 要求、8 bit、MSB first です。GP17 が CS、GP18 が SCK です。

### DUT を使用する場合

給電を止め、3組のジャンパを外して [DUT 配線](#dut) に切り替えます。診断 UART は TP04、タイマ入力は TP05、I²C は TP06 を選びます。TP06 では i2c_device を有効にしてください。

```powershell
python -m pytest -q tp/test_dut.py -k tp04 --rig=profiles/pico.local.json --hardware --reports
```

A・B 両方式のコマンドと断線・パルス欠落の模擬検査は `python -m pytest -q checks/test_protocols.py` で実行します。

## 参照資料

- [ST UM2505 §7.6.5、表15](https://www.st.com/resource/en/user_manual/um2505-getting-started-with-stm32g4-series-nucleo64-board-stmicroelectronics.pdf) ／ [ST AN4776 §2](https://www.st.com/resource/en/application_note/an4776-generalpurpose-timer-cookbook-for-stm32-microcontrollers-stmicroelectronics.pdf)
- [Pico pinout](https://pip-assets.raspberrypi.com/categories/1005-raspberry-pi-pico-2/documents/RP-008301-DS-1-Pico-2-Pinout.pdf) ／ [MicroPython RP2](https://docs.micropython.org/en/v1.27.0/rp2/quickref.html) ／ [I2CTarget](https://docs.micropython.org/en/v1.27.0/library/machine.I2CTarget.html) ／ [StateMachine](https://docs.micropython.org/en/v1.27.0/library/rp2.StateMachine.html)

## 接続監視と版の記録

PC と Pico の main.py は同時に更新します。接続時に FW 版 2.1.0 を照合し、不一致なら試験を中止します。Pico の UID と版は TP の environment.json とレポートの「実行環境」に残ります。

- PC は USB 通信を直列化し、待機中も約 5 秒ごとに生存確認を送ります。最長 20.48 秒のシーケンス中は送信を待ちます。
- Pico は命令完了後 30 秒間、有効な命令を受けないと release を呼びます。途中まで届いた行では延長しません。再開には再接続が必要です。
- 処理中に切断した場合は処理の残り時間もかかります。USB 書き込みの停止や FW のハングには対応できません。外部の非常停止回路が必要です。負荷を外し、別給電での USB 切断と PC プロセス強制終了を個別に試し、PWM・GPIO・仮想周辺の解放時間を実測してください。実機未確認です。

DUT が診断コマンド VERSION? に対応する場合だけ、--dut の JSON に `"read_dut_version": true` を指定します。書込みやリセット、待機の後、各 TP の開始前に UART で照会します。dut/agent.c のビルド時に BENCH_FW_ID を文字列（例 `"a1b2c3d"`）で定義します。英数字・ピリオド・ハイフン・下線の 1～8 文字です。応答は V: と ID、改行です。未設定の unknown や形式不正では試験を中止します。既定では照会しません。

### 無人試験での制限時間

既定は無効です。無人試験では各 TP の `@tp.case` の上に `@pytest.mark.pico_timeout(300)` のように秒数を正の整数で指定します。300 秒は例です。`import pytest` と `lab` が必要です。接続完了から FW 書込み、初期化、試験、終了時の再開処理までを含みます。繰り返しやデバッガ停止中も時計は進みます。

期限を過ぎると、試験処理が停止中でも別スレッドが全 Pico の生存確認を止め、再出力を禁止し、実行結果の events.jsonl に ERROR（watchdog）を記録して release を要求します。実行中の命令は完了待ちです。試験処理が戻らない場合、pytest の終了とレポート生成は保留になります。プロセス全体の停止や通信障害時はこの処理も保証できません。Pico 以外の電源や AWG は対象外です。負荷の非常停止には独立した回路を使います。

### 最大長シーケンスの確認

実機未測定です。シーケンス送信の制限は 2,048 バイトごとに 1 秒、端数切り上げです。約 11 KB なら 6 秒です。応答待ちは別途 25 秒です。送信時間は PC の USB 書込み呼び出しの所要時間で、Pico 側の受信完了時間とは異なります。短い書込みはエラーとして扱います。

DUT と負荷を外し、GP12～15 を開放します。profiles/pico_io.json を profiles/pico_io.local.json にコピーし、port と uid を合わせます。次の例は **実機で GP12～15 を駆動** します。各回の write_s と timeout_s の差を記録し、全回が応答まで完了することを確認します。途中切断時の解放時間は別途、オシロで測定します。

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

### Pico FW 更新手順

1. pico/main.py を変更したら FW_VERSION と mtb/bench.py の PICO_FW を新しい同一の版にします。
2. `python -m pytest -q checks/test_pico_revision.py` で表示される SHA-256 を、新しい版とともに checks/test_pico_revision.py の REVISIONS に追記します。既存の版は上書きしません。計算時は UTF-8 の改行を LF に統一します。
3. 同じ検査を再実行し、PC と Pico の両方を更新します。CI は変更前との版比較も行います。
