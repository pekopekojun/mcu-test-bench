# TP の作成と試験仕様 JSON

`python -m hil.catalog` で artifacts/tp_catalog.json を生成する。機器接続・TP 実行は不要。[出力例](tp_catalog.json) と [記述例](../tp/test_faults.py) を参照。TP の変更時は `python -m hil.catalog -o docs/tp_catalog.json` で出力例も更新する。CI で一致を確認する。

要求 ID は任意。例は `requirement=["SWR-001", "SWR-002"]`。[マトリクスと要求対応表](advanced.md)を参照。

各テスト関数に [@tp.case](../hil/tp.py) を1つ付ける。コメントと docstring は補足説明に自由に使える。分類の値には / や : も使用できる。

```python
from hil import Lab, tp

@tp.case(
    id="TP19",
    category1="電源",
    category2="起動/停止",
    category3="正常系",
    description="起動波形を記録する。",
    preparation="オシロを電源出力に接続し、起動時の取得範囲を設定する。",
    viewpoint="性能",
    criteria="立上り時のオーバーシュートが製品仕様の上限以下であること（目視判定）。",
)
def test_tp19_raw_wave(lab: Lab, evidence_dir):
    waveform = lab.scope.capture()
    waveform.save(evidence_dir, "startup", caption="起動時の電圧波形")
```

- cases の各要素が Excel の1行に相当する。id、分類3項目、概要 description、準備 preparation、試験観点 viewpoint、判定基準 criteria は必須。オフライン生成のため、デコレータには文字列リテラルを使う。固定値の pytest.mark.parametrize では概要と分類に {引数名} を使える。
- viewpoint は集計用に主な観点を1つ書く（正常系、異常系、境界値、限界値、性能など）。分類3が正常系でも、精度を評価する場合は観点を性能にできる。許容範囲を使うだけで境界値試験とは扱わない。
- criteria はケース全体の合格条件を文章で示す。個々の数値や応答の自動判定は tp.expect_equal / tp.expect_range、条件待ちは tp.wait_until に記述する。
- steps の operation は実行コード、expected は判定式、check は構造化した判定条件。静的な記載順であり、合否や実測値は含まない。tp/ 配下の test_*.py のトップレベル関数を対象とする。代入、関数呼出し、assert、with、ローカル関数定義に対応。if 文や for 文の代わりに固定パラメータと tp.endurance を使う。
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
