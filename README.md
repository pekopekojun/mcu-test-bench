# cortex-m-hil

Cortex-M の実機試験を Python と pytest で書くためのフレームワークです。テストプログラム（TP）は装置の役割を呼び出し、型番や配線ごとの差は [プロファイル](profiles/) で指定します。共通基板は保留中です。

**[最初に読む手順・接続表・ドライバ追加方法](docs/instruments.md)** ／ [TP 一覧](tp/) ／ [API 定義](hil/api.py)

## 説明資料とテスト作成

- [フレームワーク説明資料（HTML・全8ページ）](docs/HIL_Overview.html) をダウンロードし、ブラウザで開く。左右キーで移動、印刷で全ページを出力できる。
- [AI向けTP作成指示書](docs/AI_TP_Guide.md) に依頼テンプレート、試験観点の選び方、実装例、検証手順をまとめた。

## 実機なしで始める

Python 3.12 の仮想環境で実行します。実機ドライバはホストでの模擬試験まで確認済みです。実機動作は未確認です。

```sh
python -m pip install -r requirements.txt
python -m pytest -v tp
```

例えば [TP09](tp/test_timer.py) は AD3 ロジアナが待機してから Pico で刺激を与え、MCU のカウンタと実測値を照合します。既定は PC 内の模擬配線です。

```python
def send_16_pulses():
    lab.pulses.send(frequency_hz=16_000, count=16)

trace = lab.logic.capture_bit(line=1, on_armed=send_16_pulses)
count_from_mcu = int(lab.uart.query("COUNT?"))
tp.expect_equal(actual=trace.rising_edges, expected=16, description="入力エッジ数")
tp.expect_equal(actual=count_from_mcu, expected=trace.rising_edges, description="MCUとロジアナの計数一致")
```

| 試験 | 役割 | 実機候補 |
|---|---|---|
| [TP01〜03](tp/test_signals.py) | 矩形波と DC の生成、アナログ波形取得、デジタル入力 | AD3、DHO800/900 |
| [TP04〜06](tp/test_dut.py) | UART、タイマ、I²C アドレス NACK 復帰 | Pico、UART は AD3 にも対応 |
| [TP07](tp/test_spi.py) | SPI ループバック | Pico または AD3 |
| [TP08](tp/test_power.py) | 電流制限と電圧設定・読戻し | DP832 / DP832A |
| [TP09](tp/test_timer.py) | ロジアナと MCU のパルス数照合 | AD3 ＋ Pico |
| [TP10〜14](tp/test_faults.py) | UART・SPI・I²C の異常検出と正常復帰 | [Pico 1台、配線・DUT 実装・CAN FD 方針](docs/faults.md) |

実機用 TP は配線を確認し、ファイルを一つ選んで --hardware と --rig を明示します。CI では模擬 TP、従来の A/B 試験、ホスト検証、C コードのテストを実行します。旧 [設計資料](docs/CortexM_HIL_Design.html) は初期構想の記録です。

## 既存 Pico 用テストと DUT ファーム

以下の --bench コマンドは従来の tests/ 用です。新しい tp/ とは別に起動します。従来の pico-* 指定では --hardware を使用せず実機を操作します。

## 1. PC だけで試す

このファイルのあるディレクトリで実行。Python 3.10 以降を想定。Windows では仮想環境の python を直接指定できる。

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q --bench=sim-a --junitxml=artifacts/a.xml
.\.venv\Scripts\python.exe -m pytest -q --bench=sim-b --junitxml=artifacts/b.xml
```

以下は仮想環境の Python が有効な場合の表記。何も指定しない場合は sim-a。模擬モードでは実機にアクセスしない。

```sh
python -m pytest -q
python -m pytest -q --bench=sim-b -k i2c
python -m pytest -q --inject=lost-edge -k input_count --tb=short
python -m pytest -q --inject=open-wire -k input_count --tb=short
```

最後の2行は意図的に失敗させる。lost-edge では 16 パルス指示に対して DUT が 15 を返し、open-wire では帰還データが 0 になる。後者は DUT の判定を保留する。両方とも pytest の終了コードは非ゼロ。出力の deselected は、選択しなかった別の試験構成を表す。

| 実行指定 | 対象 | 実行件数 |
|---|---|---:|
| sim-a / sim-b | UART、入力カウント、I²C のソフトモデル | 各8 |
| pico-loop | DUT を外して Pico の自己試験 | 5 |
| pico-a / pico-b | 実 DUT の UART と入力カウント | 各4 |
| pico-a / pico-b に --i2c 追加 | 上記に I²C レジスタと NACK 復帰を追加 | 各8 |

artifacts/モード/UTC実行ID/events.jsonl に機器操作・応答と各フェーズの結果を保存する。EXPECTATION_FAILED は期待値不一致、EXECUTION_ERROR は治具・通信などを含む実行エラー。例外分類だけで不具合の帰属は確定できない。時刻は PC の記録用。端子間の遅延には使えない。

<a id="pico-setup"></a>

## 2. Pico 単体での試験手順

**3.3 V のデジタル信号だけを扱う試作。** まず DUT、負荷、電力段を外す。専用の試験用 Pico / Pico 2 に、ボード対応の MicroPython（v1.27.0 の API を参照）を用意する。既存 main.py を上書きするため空の試験用ボードを使う。COM7 は例。ポートを占有するシリアル端末を閉じる。

```powershell
python -m pip install mpremote
python -m serial.tools.list_ports -v
python -m mpremote connect COM7 fs cp pico/main.py :main.py
```

電源を外し、下表の3組だけをつなぐ。再接続すると main.py が自動実行される。GP は GPIO 番号。括弧内が Pico ヘッダの物理ピン番号。

| 機能 | 接続 |
|---|---|
| UART0 | GP0 (1) と GP1 (2) |
| パルス | GP10 (14) と GP11 (15) |
| SPI0 | GP19 (25) と GP16 (21) |

```powershell
python -m pytest -q --bench=pico-loop --port=COM7
```

Linux の例は `--port=/dev/ttyACM0`。SPI は Pico がコントローラ、モード0、500 kHz 要求、8 bit、MSB first。GP17 (22) が CS、GP18 (24) が SCK。単体試験で確認するのは送受信データのみ。I²C の自己試験は含まない。

## 3. DUT に接続する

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

Pico は USB シリアルから @ に続く JSON 1行を受け取る。seq、op、args を使った1要求1応答。hello、release、line、burst、spi、register を実装。I²C には machine.I2CTarget 対応ビルドが必要。USB のタイムアウトは 2 秒。タイムアウト後の自動再送は行わず、状態を確認してから再開する。

### パルスと計測器の限界

- PIO 1周期は High 5 tick、Low 5 tick。1〜16個、1〜20 kHz、Duty 50% の要求を受ける。GP11 を1周期2点で読む。実際の周波数には分周丸め等がある。帰還は配線の補助確認で、エッジ数・周波数・ジッタの独立保証にはならない。
- scope_dho.py は RIGOL DHO800/900 の現在値を読む単独例。VISA ランタイム、または別途 PyVISA-py と接続に応じた依存パッケージが必要。オシロの表示チャネル・レンジ・プローブ倍率・時間軸・トリガは設定済みとする。IP は例。

```powershell
python scope_dho.py "TCPIP0::192.0.2.10::INSTR" --channel=1
```

- 周波数は Hz、PDUTy は応答の数値をそのまま返す。既知の連続波で単位を照合する。単発のパルス列との同期や、新規波形の保証は未実装。上記コマンドだけで過去波形を誤判定しないようにするにはトリガ待ち・取り込み完了の確認を別途実装する。

## 4. 動作確認の範囲

PC 側で実施した内容。実機試験の合格を示すものではない。

- Python 3.12、pytest 9.2 で sim-a と sim-b 各8件が合格。模擬異常2種は各3件の想定どおりの失敗を確認。ホストの追加確認は `python -m pytest -q checks` で実行する。
- C99 のホスト実行試験は次のコマンドの後に生成プログラムを実行。テスト用マクロなしでは公開シンボルを生成しないことも確認。
- MicroPython 1.27 用 mpy-cross で main.py の構文を確認。仮想シリアルと模擬周辺機能で USB の要求と応答、Pico のコマンド処理、A の C コードの連携を確認。実際の USB・PIO・I²C 等の動作は未確認。
- 検証用の checks/verify_pio_model.py は手動で命令に換算した等価モデル。任意で rp2040-pio-emulator==0.88.0 を導入し実行できる。1〜16パルスに対し、理想ループバックのエッジ間隔とサンプル値を確認。ファームを変更した際は別途モデルとの一致を再確認する。

```sh
gcc -std=c99 -Wall -Wextra -Werror -pedantic -DENABLE_BENCH_AGENT dut/agent.c checks/test_agent.c -o check_agent
./check_agent
```

## 参照資料

- [ST UM2505 §7.6.5、表15](https://www.st.com/resource/en/user_manual/um2505-getting-started-with-stm32g4-series-nucleo64-board-stmicroelectronics.pdf) ／ [ST AN4776 §2](https://www.st.com/resource/en/application_note/an4776-generalpurpose-timer-cookbook-for-stm32-microcontrollers-stmicroelectronics.pdf)
- [Pico pinout](https://pip-assets.raspberrypi.com/categories/1005-raspberry-pi-pico-2/documents/RP-008301-DS-1-Pico-2-Pinout.pdf) ／ [MicroPython RP2](https://docs.micropython.org/en/v1.27.0/rp2/quickref.html) ／ [I2CTarget](https://docs.micropython.org/en/v1.27.0/library/machine.I2CTarget.html) ／ [StateMachine](https://docs.micropython.org/en/v1.27.0/library/rp2.StateMachine.html)
- [RIGOL DHO800/900 Programming Guide §3.17.2](https://download.rigol.com/en/Manual/Digital%20Oscilloscope/DHO900/DHO800900_ProgrammingGuide_EN.pdf)

## Excel 用の試験仕様データ

`python -m hil.catalog` で artifacts/tp_catalog.json を生成する。機器接続・TP 実行は不要。[出力例](docs/tp_catalog.json) と [記述例](tp/test_faults.py) を参照。TP の変更時は `python -m hil.catalog -o docs/tp_catalog.json` で出力例も更新する。CI で一致を確認する。

各テスト関数に [@tp.case](hil/tp.py) を1つ付ける。コメントと docstring は補足説明に自由に使える。分類の値には / や : も使用できる。

```python
from hil import Lab, tp

@tp.case(
    id="TP15",
    category1="電源",
    category2="起動/停止",
    category3="正常系",
    description="起動波形を記録する。",
    preparation="オシロを電源出力に接続し、起動時の取得範囲を設定する。",
    viewpoint="性能",
    criteria="立上り時のオーバーシュートが製品仕様の上限以下であること（目視判定）。",
)
def test_tp15_raw_wave(lab: Lab, evidence_dir):
    waveform = lab.scope.capture()
    waveform.save(evidence_dir, "startup", caption="起動時の電圧波形")
```

- cases の各要素が Excel の1行に相当する。id、分類3項目、概要 description、準備 preparation、試験観点 viewpoint、判定基準 criteria は必須。オフライン生成のため、デコレータには文字列リテラルを使う。固定値の pytest.mark.parametrize では概要と分類に {引数名} を使える。
- 仕様 JSON v4 では旧 viewpoint の説明文を criteria に移す。viewpoint は集計用に主な観点を1つ書く（正常系、異常系、境界値、限界値、性能など）。分類3が正常系でも、精度を評価する場合は観点を性能にできる。許容範囲を使うだけで境界値試験とは扱わない。
- criteria はケース全体の合格条件を文章で示す。個々の数値や応答の自動判定は tp.expect_equal / tp.expect_range に記述する。
- steps の operation は実行コード、expected は判定式、check は構造化した判定条件。静的な記載順であり、合否や実測値は含まない。tp/ 配下の test_*.py のトップレベル関数を対象とする。代入、関数呼出し、assert、with、ローカル関数定義に対応。分岐やループは未対応。
- 波形画像は上記の save 呼び出しから自動抽出する。第1引数は evidence_dir、第2引数は拡張子なしの固定名。caption は省略時に固定名を使用。複数回保存できる。Wave.save は取得サンプルから PNG と CSV を生成する。測定器本体の画面キャプチャは含まない。
- 別の方法で保存する画像は @tp.case に `images=(tp.image("screen.jpg", "測定画面"),)` を追加し、TP 内で同名のファイルを evidence_dir に保存する。自動抽出分との重複は不可。英数字・ハイフン・アンダースコアと拡張子 .png / .jpg / .jpeg が使える。
- JSON v4 の cases[].images に file、caption、required を格納する。実行後は各ケースの images.json に画像の相対パス、読込可否、幅・高さを記録する。欠落・破損は試験失敗。画像だけの試験は保存成功を判定し、波形の良否は別途確認する。

### 判定条件と実測値

```python
tp.expect_equal(actual=lab.uart.query("SPI?"), expected="SHORT",
                description="クロック不足の検出")
tp.expect_range(actual=pwm.frequency_hz, minimum=15840, maximum=16160,
                unit="Hz", description="PWM周波数")
```

- TP 内で1行につき1つの判定を記述する。equal は一致、range は上下限を含む。範囲、説明、単位には固定値または pytest のパラメータを使う。等価判定で変数を比較する場合、仕様には expected.expression、結果には評価済みの expected を保存する。バイト列は hex で表す。
- 仕様 JSON の cases[].steps[].check に operator、description、unit と expected または minimum・maximum を格納する。actual_expression は測定式。通常の assert も仕様上の式として残せるが、判定別の実測値を保存する場合は tp.expect_equal / tp.expect_range を使う。
- 実行後は各ケースの evidence_dir に checks.json ができる。同じ版の仕様とケース ID・ソース行番号（id と line）で照合する。checks 配列には判定条件、actual、result（PASS / FAIL）を記録する。最初の不一致で停止し、失敗分まで保存する。未実行の判定や測定中の例外は PASS に含めない。画像や治具のエラーを含むケース全体の判定は pytest の結果を使用する。
