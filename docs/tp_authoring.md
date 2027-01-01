# TP の作成と試験仕様 JSON

テストプログラム（TP）に試験の目的と手順を書くと、一覧表の元になる仕様 JSON を生成できます。**1ケースが表の1行**に相当します。

## 1　機器なしで試す

リポジトリ直下で、目的に合ったコマンドを実行します。

| 目的 | コマンド | 確認先 |
|---|---|---|
| 全 TP の仕様を出す | `python -m mtb.catalog` | `artifacts/tp_catalog.json` |
| TP01 だけ模擬実行する | `python -m pytest tp/test_signals.py -k tp01 --reports` | `artifacts/simulation/<実行ID>/` の Excel・HTML |
| TP 変更後にリポジトリの見本を更新する | `python -m mtb.catalog -o docs/tp_catalog.json` | [仕様 JSON](tp_catalog.json)。CI で一致を確認 |

`-m` は指定した Python モジュールを起動するオプションです。`mtb.catalog` は TP のソースを読み取るだけなので、測定器への接続や試験の実行はありません。

## 2　試験の目的と条件を書く

[TP01 のコード](../tp/test_signals.py)を例にします。各テスト関数の直前に `@tp.case(...)` を1つ置きます。

```python
@tp.case(
    id="TP01",
    category1="PWM",
    category2="波形測定",
    category3="正常系",
    description="16 kHz、Duty 25% の矩形波をオシロで測る。",
    preparation="AWG出力をオシロ入力に接続し、DC結合にする。",
    viewpoint="性能",
    criteria="PWMの周波数とデューティ比がそれぞれの許容範囲内にあること。",
)
```

| 表の項目 | Python・JSON の項目 | TP01 での意味 |
|---|---|---|
| 試験 ID | `id` | TP01 |
| 分類1 | `category1` | PWM（対象機能） |
| 分類2 | `category2` | 波形測定（操作） |
| 分類3 | `category3` | 正常系（条件） |
| 試験概要 | `description` | 16 kHz、Duty 25% の矩形波を測る |
| 試験準備 | `preparation` | 波形発生器とオシロを接続し、DC 結合にする |
| 観点 | `viewpoint` | 性能。何を評価するか |
| 判定基準 | `criteria` | 周波数と Duty が両方とも許容範囲内なら合格 |
| 要求 ID（任意） | `requirement` | TP01 は未指定。複数なら `["SWR-001", "SWR-002"]` |

上の必須8項目には文字列を直接書きます。コメントや docstring は自由に書けます。分類は個別の項目なので、値に `/` や `:` を含められます。

**分類3と観点の使い分け**　TP01 は正常な信号を入力するので分類3は「正常系」です。測定精度を評価するため、観点は「性能」です。観点は正常系・異常系・境界値・限界値・性能などから主なものを1つ選びます。許容範囲を設定するだけでは境界値試験になりません。

## 3　操作と期待値を書く

TP01 の関数から、波形取得と周波数判定を抜粋します。実際の TP では Duty も 24～26% の範囲で判定します。

```python
def test_tp01_scope_measures_16khz_25_percent_pwm(lab: Lab, evidence_dir, record):
    with lab.awg.square(frequency_hz=16_000, duty_percent=25, low_v=0, high_v=3.3):
        waveform = lab.scope.capture()

    waveform.save(evidence_dir, "scope_pwm", caption="オシロのPWM波形（16 kHz、25%）")
    pwm = waveform.pwm(threshold=1.65, hysteresis=0.2)
    tp.expect_range(
        actual=pwm.frequency_hz,
        minimum=15840,
        maximum=16160,
        unit="Hz",
        description="PWM周波数",
    )
```

| コード | 仕様 JSON の格納先 | 内容 |
|---|---|---|
| `lab.awg.square(...)`、`lab.scope.capture()` | `steps[].operation` | 信号出力、波形取得などの操作 |
| `actual=pwm.frequency_hz` | `steps[].actual_expression` | 測定値を取り出す式 |
| `tp.expect_range(...)` | `steps[].expected` | 人が読める判定式 |
| 同じ判定の上下限・単位 | `steps[].check` | 集計に使える数値や文字列 |
| `waveform.save(...)` | `images[]` | 必要な画像の名前・説明・必須フラグ |

### 周波数判定の出力例

[仕様 JSON](tp_catalog.json) の `cases` から TP01 を探し、`steps` の周波数判定を見ると次のようになります。

```json
{
  "line": 25,
  "depth": 0,
  "check": {
    "operator": "range",
    "unit": "Hz",
    "minimum": 15840,
    "maximum": 16160,
    "description": "PWM周波数"
  },
  "actual_expression": "pwm.frequency_hz",
  "expected": "15840 <= pwm.frequency_hz <= 16160"
}
```

### 判定方法の選び方

| 目的 | 書き方 | 判定内容 |
|---|---|---|
| 応答を確認 | `tp.expect_equal(actual=lab.uart.query("SPI?"), expected="SHORT", description="クロック不足の検出")` | 完全一致 |
| 許容差を確認 | `tp.expect_range(...)` | 下限・上限を含む |
| 状態変化を待つ | `tp.wait_until(...)` | [条件待ちの例](automation.md#wait) |
| 式を直接確認 | `assert ...` | 仕様に式が残る。判定別の実測値を残すには上の equal / range を使用 |

判定は1行に1つずつ書きます。引数は複数行に分けられます。範囲・説明・単位には固定値か pytest のパラメータを使います。等価判定の期待値が変数なら、仕様には `expected.expression`、結果には評価済みの `expected` が入ります。バイト列は16進表記です。

## 4　画像を残す

| 残すもの | TP での指定 | 実行時の処理 |
|---|---|---|
| 取得サンプルから描いた波形 | `waveform.save(evidence_dir, "scope_pwm", caption="PWM波形")` | PNG と CSV を生成。画像名は自動抽出 |
| 測定器本体の画面など | `@tp.case` に `images=(tp.image("screen.jpg", "測定画面"),)` を追加 | TP 側で取得し、同名で `evidence_dir` に保存 |

波形の保存名は拡張子なしの固定文字列です。`caption` を省略すると保存名が説明になります。画像は複数指定できます。英数字・ハイフン・アンダースコアと拡張子 `.png`、`.jpg`、`.jpeg` を使い、自動抽出分と重複させません。

**目視判定が必要な場合**は `criteria` に確認箇所と合格条件を書きます。画像だけの試験で自動確認できるのは保存と読込みの成否までです。波形の良否は人が確認します。

## 5　仕様と結果を照合する

| いつ | ファイル | 分かること |
|---|---|---|
| 仕様生成時 | `tp_catalog.json`（v4） | 全ケースの手順・期待値・画像要件。実測値と合否は含まない |
| 試験実行後 | `case.json` | 実行時点のケース仕様 |
| 試験実行後 | `checks.json` | 各判定の実測値 `actual` と結果 `result`（PASS / FAIL） |
| 試験実行後 | `images.json` | 画像の相対パス、読込可否、幅・高さ |
| レポート生成後 | `report.xlsx`、`report.html` | [試験全体の結果と証跡](automation.md) |

同じ版の仕様と結果を、ケース ID（`id`）とソース行番号（`line`）で照合します。最初の不一致で停止し、失敗した判定まで記録します。未実行や測定中の例外は PASS に含めません。必須画像の欠落・破損や治具エラーもあるため、ケース全体の合否は pytest の結果で確認します。

## 6　TP を追加するときのルール

| 項目 | 書き方 |
|---|---|
| 配置 | `tp/test_*.py` のトップレベルにテスト関数を作成 |
| 手順 | 代入、関数呼出し、`assert`、`with`、ローカル関数定義。仕様にはコードの記載順で出力 |
| 条件違い | `if` による分岐は避け、固定値の `pytest.mark.parametrize` を使用。概要と分類では `{引数名}` を使用可能 |
| 繰り返し | `for` の代わりに `tp.endurance` を使用。[条件の組合せ・連続試験](automation.md#matrix) |
| AI に作成を依頼 | [依頼文のひな形と作成ルール](AI_TP_Guide.md) |
