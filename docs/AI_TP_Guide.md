# AI向け指示書｜Cortex-M 統合テストの作成

[時間測定・デバッガ・仮想周辺・要求ID・連続試験の記述例](advanced.md)

[Pico の GPIO・単発パルス・PWM・ADC・時間指定シーケンス](pico_io.md) ／ [Pico 本体のソース](../pico/main.py)

あなたは組込みソフトのテスト設計者です。要求仕様を読み、既存の Python / pytest フレームワークで、人が刺激と合否条件を追えるテストプログラム（TP）を作成してください。成果物は実行可能な TP、更新した仕様 JSON、検証結果、未確認事項です。

## 1　依頼者が渡す情報

以下を依頼文にコピーできます。既存資料で判明する内容は AI が補い、根拠を示してください。

~~~text
docs/AI_TP_Guide.md に従って TP を追加してください。
要求ID・仕様書の版と該当節：
対象MCU・ボード・FW版：
試験対象の機能とDUT側の役割：
前提状態・初期化・配線・使える機器：
入力値・時間条件・異常の与え方：
期待する出力・許容差・タイムアウト・復帰条件：
結果を観測する端子・コマンド・必要な画像：
実行範囲：PC上の模擬試験まで
~~~

最初に [既存TP](../tp/)、[仕様一覧](tp_catalog.json)、[型と役割](../hil/api.py)、[デコレータ](../hil/tp.py)、[判定](../hil/expectations.py)、[配線表](instruments.md)、[異常注入](faults.md) を確認します。仕様と実装が矛盾する場合は両方の箇所を示してください。実装が返した値をそのまま正解にしてはいけません。

## 2　要求を試験に分解する

作成前に下表を埋めます。要求IDは TP 番号と区別し、対応は提出時にも示します。

| 要求・根拠 | 分類1 / 2 / 3 | 主観点 | 刺激 | 独立した観測 | 合格条件 | 実現可否 |
|---|---|---|---|---|---|---|
| 例・既存TP11、docs/faults.md | SPI / スレーブ受信 / クロック不足 | 異常系 | 16→12→16クロック | DUTの診断UART | OK:A5→SHORT→OK:12 | PicoとDUTフックが必要 |

- 既存試験との重複を確認します。目的が異なる場合は別ケースにし、同じ手順の入力差はパラメータ化します。実機で配線や機器構成が変わる場合はファイルを分けます。
- 主観点は設計者が決めます。指定がなければ根拠のある候補を提示し、推定と明記します。複数観点を一つの曖昧な合否にまとめません。
- 仕様不足で判定できない箇所は「保留」とし、不足する数値・単位・観測手段を列挙します。実装できる独立ケースは進めます。架空コマンド、常に成功する代替処理、根拠のない閾値や待ち時間は追加しません。

| viewpoint | ケースを選ぶ基準 |
|---|---|
| 正常系 | 代表的な有効入力で値や状態遷移を確認する |
| 異常系 | 正常を確認し、異常を注入して検出・拒否と次の正常復帰を確認する |
| 境界値 | 有効域の両端とその内外を最小刻みで選ぶ。例として整数1～10なら0、1、2、9、10、11。範囲外の期待動作と印加可否を確認する |
| 限界値 | 仕様内の最大負荷・最小間隔などで成立条件を確認する。機器やDUTの安全定格を超えない |
| 性能 | 周波数、遅延、精度等の測定点・単位・許容差・サンプル条件を示す。USB往復時間から端子間遅延を推定しない |

分類3と観点は独立です。例えば通常動作のPWM精度は分類3が正常系、観点が性能です。範囲判定を使うだけでは境界値試験になりません。

## 3　実現手段を決める

| 用途 | TPからの呼び出し | 注意点 |
|---|---|---|
| 相補PWM | lab.logic.capture(signals=["PWM_U", "PWM_UN"]) | [TP16](../tp/test_complementary.py)。端子は --dut の signals に記載 |
| 条件待ち | tp.wait_until(condition=lambda: lab.debug.read_variable("ready") == 1, timeout_ms=500, description="起動完了") | 判定は独立した文にする。実機固有変数は模擬モデルにも追加 |
| SWD | lab.debug.read_memory(0xE000ED00) / lab.debug.read_variable("uart_error") | [TP15](debug.md)。変数は実機と同一版のELFが必要。模擬はCPUIDのみ |
| DUT診断 | lab.uart.query("PING") | コマンドは対象FWで確認。診断系と異常注入先を区別 |
| SPI通常通信 | lab.spi.transfer(data) | Pico等がマスター。ループバックだけではDUTを検証できない |
| パルス・計数 | lab.pulses.send(frequency_hz=16000, count=16) | [TP09](../tp/test_timer.py) のようにロジアナ待機後に刺激を開始 |
| UART異常 | lab.faults.uart_frame(value=0x55, error="parity") | 8E1、単一バイト。none / parity / framing |
| SPI異常 | lab.faults.spi_frame(data=bytes.fromhex("A5 5A"), clock_bits=12) | 1～4バイト、1～データ長分のビット。0クロックは非対応 |
| I²C異常 | lab.faults.i2c_reply(register=0x10, data=bytes([255])) | DUTがマスター。アドレスNACKは with lab.faults.i2c_address_nack() を使用 |
| アナログ・デジタル | lab.scope.capture() / lab.logic.capture_bit(line=0) | トリガ、時間窓、分解能、しきい値を確認 |
| 発生器・電源 | lab.awg.square(...) / lab.power.supply(...) | with で出力範囲を限定し、上限と終了時の状態を確認 |

FW 書込みは [共通の初期化処理](automation.md) に任せ、TP 内から自動で有効化しない。型番、ID、Pack、ELF を推測で補完しない。

TP は役割を呼び出し、型番・COM・UID は profiles/ で管理します。製品固有の通信や機能が不足する場合は追加すべきドライバ、DUTフック、模擬モデルとその検証を区別して報告します。CAN/CAN FD 制御は未実装です。

## 4　実装する

tp/test_*.py にトップレベルの test_ 関数を作ります。下記は既存 TP11 の短縮例です。同じIDで追加せず、カタログで未使用の TP＋数字を選んでください。

~~~python
from hil import Lab, tp

@tp.case(
    id="TP11",
    category1="SPI",
    category2="スレーブ受信",
    category3="異常系・クロック不足",
    description="16クロック必要なフレームを12クロックで打ち切る。",
    preparation="診断UARTとGP17～19を接続し、DUTをMode 0に設定する。",
    viewpoint="異常系",
    criteria="短いフレームを検出し、次の正常フレームを受理できること。",
)
def test_tp11_spi_detects_early_cs_release(lab: Lab):
    lab.faults.spi_frame(data=bytes.fromhex("A5 5A"))
    tp.expect_equal(actual=lab.uart.query("SPI?"), expected="OK:A5",
                    description="注入前の正常受信")

    lab.faults.spi_frame(data=bytes.fromhex("A5 5A"), clock_bits=12)
    tp.expect_equal(actual=lab.uart.query("SPI?"), expected="SHORT",
                    description="クロック不足の検出")

    lab.faults.spi_frame(data=bytes.fromhex("12 ED"))
    tp.expect_equal(actual=lab.uart.query("SPI?"), expected="OK:12",
                    description="次フレームの正常受信")
~~~

- 全8項目をキーワードで指定します。description は操作概要、preparation は配線・初期状態、criteria はケース全体の合格条件です。必要なリセットやモード設定は可能な範囲でコード化し、前のTPの状態に依存させません。
- 自動判定は tp.expect_equal または tp.expect_range で独立した文にします。範囲は両端を含みます。例は tp.expect_range(actual=pwm.frequency_hz, minimum=15840, maximum=16160, unit="Hz", description="PWM周波数")。許容差を緩めて失敗を消さないでください。
- 波形を残すときは evidence_dir を引数に加え、判定より先に waveform.save(evidence_dir, "scope_pwm", caption="PWM波形") を呼びます。PNGとCSVが残ります。別途保存する画像は images=(tp.image("screen.jpg", "測定画面"),) として宣言し、同名ファイルも保存します。画像のみの成功は目視合格を意味しません。
- [カタログ生成器](../hil/catalog.py) はコードを実行せず構文を読みます。デコレータは固定値、パラメータは位置引数2つの pytest.mark.parametrize を使います。分類と概要で {引数名} が使えます。判定値に変数を使う場合、等価判定の仕様には式が残ります。分岐・ループ・動的な画像名は避け、補助処理に判定を隠しません。
- 異常送信に成功しても、DUTの検出結果が不明なら合格としません。製品FWの判定と試験エージェントだけの判定を区別してください。

## 5　検証して提出する

Python 3.12 の仮想環境でリポジトリ直下から実行します。試験作成だけの依頼で実機出力やFW書換えは行いません。

~~~sh
python -m pip install -r requirements.txt
python -m hil.catalog -o docs/tp_catalog.json
python -m pytest -v tp --junitxml=artifacts/tp.xml
python -m pytest -q checks
git diff --check
~~~

1. docs/tp_catalog.json の該当ID、分類、観点、判定基準、操作順、check、images を原仕様と照合します。JSONは手編集しません。
2. artifacts/simulation/ の今回の実行フォルダで、仕様と checks.json を同一版の id と line で照合します。失敗時は最初の不一致で止まるため未実行を合格に数えません。全体の合否は pytest を使います。
3. 機器エラー・配線不備・観測不能とDUTの期待値不一致を切り分けます。模擬モデルと期待値が同じ仮定に依存する場合は実機で独立に確認します。
4. 最終報告には「要求ID → TP ID → ファイル」「試験条件と根拠」「実行コマンド・件数・結果」「生成物」「保留事項・実機での確認点」を含めてください。
