# AI向け指示書｜Cortex-M 統合テストの作成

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

最初に [既存TP](../tp/)、[仕様一覧](tp_catalog.json)、[型と役割](../mtb/api.py)、[デコレータ](../mtb/tp.py)、[判定](../mtb/expectations.py)、[配線表](instruments.md)、[異常注入](faults.md) を確認します。仕様と実装が矛盾する場合は両方の箇所を示してください。実装が返した値をそのまま正解にしてはいけません。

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

## 3　実装する

[TP の記述ルール](tp_authoring.md)と既存 TP に合わせます。機器名・ポートは profiles/、信号名・MCU 情報は targets/ に分けます。

| 目的 | 参照先 |
|---|---|
| 正常 → 異常 → 復帰を検証 | [TP10～14](../tp/test_faults.py) ／ [DUT 側フック](faults.md) |
| パルス数や波形を照合 | [TP09](../tp/test_timer.py) ／ [TP16](../tp/test_complementary.py) |
| GPIO・ADC・PWM | [Pico 入出力](pico_io.md) |
| 要求対応・条件組合せ・反復 | [TP18](../tp/test_matrix.py) ／ [実行手順](automation.md#matrix) |
| FW・内部状態 | [共通処理](automation.md#setup) ／ [SWD](debug.md) |
| 応答時間・周期・幅 | [波形の時間測定](timing.md) |
| 仮想周辺 | [Pico 2 の仮想周辺機器](pico_io.md#virtual) |

- 未使用の TP 番号を選び、要求 ID がある場合は @tp.case の requirement に配列で指定します。ID や閾値は推測で補いません。
- 前の TP の状態に依存させず、刺激、観測、判定をコード上で区別します。送信成功と DUT 側の処理成功を別々に確認します。
- 判定は tp.expect_equal、tp.expect_range、tp.wait_until を独立した文で記述します。画像は判定前に保存します。保存成功と目視合格は区別します。
- 製品 FW と試験エージェントの処理を区別し、模擬モデルにない動作は明示します。TP 内で FW 書込みを有効化しません。

<a id="template"></a>

### 雛形

このまま `tp/test_*.py` に置けば模擬で動く完成例です。未使用の番号、実際の要求 ID、仕様に基づく値に書き換えて使います。

```python
"""UART RX に境界のバイト値を送り、DUT が受理した値を診断 UART で読む。"""

import pytest

from mtb import Lab, tp


@pytest.mark.parametrize(
    "value, expected",
    [(0x00, "OK:00"), (0x7F, "OK:7F"), (0x80, "OK:80"), (0xFF, "OK:FF")],
)
@tp.case(
    id="TP99",
    requirement=["SWR-EXAMPLE-001"],
    category1="UART",
    category2="データ受信",
    category3="正常系・{expected}",
    description="8E1 でデータ {value} を送り、受理した値を確認する。",
    preparation="診断UARTとは別のDUT RXにGP8を接続し、115200 8E1に設定する。",
    viewpoint="境界値",
    criteria="データの最小値、最上位ビットの切替り、最大値を正しく受理すること。",
)
def test_tp99_uart_accepts_boundary_bytes(lab: Lab, value, expected):
    lab.faults.uart_frame(value=value)
    tp.expect_equal(
        actual=lab.uart.query("UART?"), expected=expected, description="受理した値"
    )
```

<a id="syntax"></a>

### 使えない書き方と代わり

仕様 JSON はソースを実行せずに作るため、TP 関数では値が固定で、分岐のない書き方だけを使えます。次の書き方は `mtb.catalog` と pytest の両方でエラーになります。

| 使えない書き方 | 代わり |
|---|---|
| `if`、`for`、`while` | 条件違いは `parametrize`、反復は [`tp.endurance`](automation.md#endurance) |
| `try` / `finally` | 後始末は `with`。後始末付きの役割がなければ `contextmanager` をテスト関数の外に定義 |
| `a += 1` | `a = a + 1` |
| 関数内の `import`、`return` | `import` はファイル先頭へ。`return` は書かない |
| `parametrize` の `ids=`、`pytest.param` | 値だけのリスト。名前が必要なら `fault_name` のように引数を1つ増やす（[TP10](../tp/test_faults.py)） |
| `pytest.mark.skip` など `parametrize` 以外のマーク | 実行対象は `-k` で選ぶ。模擬にない動作は[下の手順](#unsupported) |
| `maximum=LIMIT` のような定数名や計算式 | 数値を直接書くか、`parametrize` の引数を使う |
| `description=f"..."` | 固定文字列。概要と分類だけは `"{引数名}"` を展開できる |

`tp.wait_until` の戻り値を変数に代入するとエラーにはなりませんが、判定が仕様に載りません。独立した文で書きます。

<a id="unsupported"></a>

### 模擬が対応していないとき

模擬の DUT は、既存 TP が使う応答だけを返します。正しく書いた TP でも、新しい診断コマンドや[仮想周辺](pico_io.md#virtual)の受信値などでは失敗します。次の順に判断します。

1. 失敗の原因が TP の誤りか、模擬にない動作かを、[模擬の Pico と DUT](../mtb/sim_pico.py)、[模擬の測定器](../mtb/sim.py)で確かめます。
2. **期待値や許容差は変えません。** 期待値を返すだけの応答を模擬に足すことも禁止です。
3. 模擬にない動作なら、引数に `hardware_only` を追加します。模擬では SKIP、`--hardware` では通常どおり実行されます。
4. 仕様書から動作を独立に実装できる場合だけ、模擬モデルの拡張を別の変更として提案します。

```python
def test_tp98_dut_reads_sensor(hardware_only, lab: Lab):
    with lab.peripheral.spi_slave(reply=0xA5) as sensor:
        response = lab.uart.query("SPI_READ")
        sent = sensor.received()
    tp.expect_equal(actual=sent, expected=0x12, description="マスター送信値")
    tp.expect_equal(actual=response, expected="A5", description="マスター受信値")
```

上は関数だけの抜粋です。`SPI_READ` は DUT 側に用意する診断コマンドの例で、必要になるフックは報告に含めます。**模擬で失敗する既存の動作を隠すために `hardware_only` を使ってはいけません。**

## 4　検証して提出する

Python 3.12 の仮想環境でリポジトリ直下から実行します。試験作成だけの依頼で実機出力やFW書換えは行いません。

~~~sh
python -m pip install -r requirements.txt
python -m mtb.catalog -o docs/tp_catalog.json
python -m pytest -v tp --reports --junitxml=artifacts/tp.xml
python -m pytest -q checks
git diff --check
~~~

1. docs/tp_catalog.json の該当ID、requirement、分類、観点、判定基準、操作順、check、images を原仕様と照合します。JSONは手編集しません。
2. artifacts/simulation/ の今回の実行フォルダで、仕様と checks.json を同一版の id と line で照合します。失敗時は最初の不一致で止まるため未実行を合格に数えません。全体の合否は pytest を使います。
3. **不良を入れると FAIL になることを確かめます。** 手順は下の「検出力の確認」です。
4. 機器エラー・配線不備・観測不能とDUTの期待値不一致を切り分けます。模擬モデルと期待値が同じ仮定に依存する場合は実機で独立に確認します。
5. 最終報告には「要求ID → TP ID → ファイル」「試験条件と根拠」「実行コマンド・件数・結果」「検出力の確認結果」「SKIP した TP と理由」「生成物」「保留事項・実機での確認点」を含めてください。

<a id="sensitivity"></a>

### 検出力の確認

模擬の DUT は正しく応答するように作られています。合格しただけでは、その TP が不良を見つけられるとは言えません。追加した判定ごとに、作業用のコピーで次を行います。

1. リポジトリを別フォルダにコピーし、模擬モデルに仕様違反を1つ入れます。例は「異常時も `OK:55` を返す」「パルスを1個減らす」「Duty を許容差より大きくずらす」です。
2. 対象の TP を実行し、**狙った判定が FAIL になる**ことを確認します。ERROR は観測の失敗なので、検出できたとは数えません。
3. 範囲判定では、上限の外と下限の外を1回ずつ試します。
4. コピーを破棄し、元のリポジトリの `git diff` に不良が残っていないことを確認します。

| 報告の例 | 入れた不良 | 結果 |
|---|---|---|
| TP10 パリティ | 模擬が `PARITY` の代わりに `NONE` を返す | 「UARTエラー種別」で FAIL |

不良を入れても合格したときは、判定を見直します。`hardware_only` の TP は模擬で確認できないため、実機で行う不良注入の方法を書きます。

## Pico の配線と判定

- TP19 は uart_jumper フィクスチャで模擬 UART を DUT からループバックに切り替えます。送信文字列による応答の作り分けは禁止です。
- TP20 は帰還自体を評価するので verify_feedback=False で生のビット列を取得し、期待値と実測値を残します。不一致は FAIL です。TP05・TP09 は DUT の評価なので、帰還不一致は試験装置の ERROR とします。
- 無人試験では [Pico の制限時間](pico_maintenance.md#timeout) を TP ごとに明示します。連続試験・デバッグの所要時間を含め、指定がなければ時間を推測しません。
