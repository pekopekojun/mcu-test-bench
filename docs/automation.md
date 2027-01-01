# 試験の実行と結果

[共通処理](#setup) ／ [条件待ち](#wait) ／ [条件の組合せ・要求対応](#matrix) ／ [連続試験](#endurance) ／ [結果・失敗時の調査](#evidence)

必要な節だけを参照してください。コマンドは Python 3.12 の環境で、リポジトリ直下から実行します。`lab` や `tp` を使う Python 例は、[TP 関数内](tp_authoring.md)の抜粋です。

## 実行オプション

| 設定 | 記載する内容 | 例 |
|---|---|---|
| `--rig` | USB 機器の個体、役割、測定条件 | [Pico 2](../profiles/pico.json)・[AD3](../profiles/ad3.json)。[設定方法](rig.md) |
| `--dut` | MCU 型番、Pack、FW、信号名、[共通処理](#setup) | [SWD 用](../targets/board.example.json)・[信号名のみ](../targets/pwm.json) |
| `--hardware` | 明示した実機構成を使用 | 実機は TP ファイルを1つ選択 |
| `--flash-fw` | 最初の lab 初期化時に1回だけ[書込み](debug.md#flash) | 既定は無効。実機限定 |
| `--requirements-json` | 要求 ID 一覧 | [例](../targets/requirements.example.json) |
| `--reports` | 試験終了時に Excel と HTML を出力 | 実機・模擬共通 |

<a id="setup"></a>

## 1　TP の前後に行う共通処理

`--dut` の JSON に書くと、すべての TP に適用されます。

| 項目 | 既定値 | 動作 |
|---|---|---|
| `reset_before` | `false` | TP の前に MCU をリセットします。[SWD プローブ](debug.md)が必要です |
| `settle_ms` | `0` | リセットの後に、指定した時間だけ待ちます |
| `read_dut_version` | `false` | 待ち時間の後に [DUT の FW 版](pico_maintenance.md#version)を読み、結果に残します |
| `resume_after` | `false` | TP の後処理で CPU を再開します。失敗したときも再開するため、停止状態を保つなら `false` のまま使います |

<a id="wait"></a>

## 2　条件の成立を待つ

次の例は、SWD で RAM 変数を書き換え、起動完了を待ちます。

```python
with lab.debug.halted():
    lab.debug.write_variable("test_request", 1)

tp.wait_until(
    condition=lambda: lab.debug.read_variable("ready") == 1,
    timeout_ms=500,
    interval_ms=10,
    description="起動完了フラグが立つ",
)
```

- `tp.wait_until` は独立した文にし、制限時間と説明をリテラルで書きます。
- 記録するのは、条件の成立を PC が確認した時間です。µs 単位の応答時間は[波形](timing.md)から測ります。
- 条件を調べる処理そのものは中断しません。
- `lab.debug` の使い方は [SWD の変数操作](debug.md#variables)を参照してください。

<a id="matrix"></a>

## 3　条件の組合せ・要求対応

[TP18](../tp/test_matrix.py) を PC で試します。

```sh
python -m pytest tp/test_matrix.py --reports --requirements-json targets/requirements.example.json
```

| 目的 | 指定方法 | TP18 での動作 |
|---|---|---|
| 要求との対応付け | `@tp.case(requirement=["SWR-001","SWR-002"], ...)` | 複数の要求と複数の TP を関連付け可能。DEMO は説明用の ID |
| 条件の組合せ | 固定値の `@pytest.mark.parametrize` を重ねる | Low / High × 1 / 100 回で4ケース。配線と FW は固定 |
| 要求ごとの結果 | `--reports` | Excel・HTML の「要求対応」に要求 ID、TP、結果を表示 |

**「未紐付け」** は要求 ID がない試験です。**NOT RUN** は[指定した要求一覧](../targets/requirements.example.json)のうち、今回の結果にない要求です。試験未設計と今回の実行対象外の両方を含みます。

実機は [TP17 の設定](pico_io.md)を使い、DUT を外して GP20 と GP21 を接続します。

```sh
python -m pytest tp/test_matrix.py --hardware --rig profiles/pico.local.json --dut targets/pico_io.json --reports
```

<a id="endurance"></a>

## 4　連続試験

TP18 では GPIO を繰り返し読みます。次は UART の応答確認に応用する例です。`uart` が使える機器設定と、`PING` に `PONG` を返す DUT が必要です。

```python
def check_uart(index, rng):
    assert lab.uart.query("PING") == "PONG"

count = tp.endurance(check_uart, folder=evidence_dir, iterations=10000,
                     duration_s=3600, seed=42, stop_on_failure=False)
```

| 項目 | 上の例での動作 |
|---|---|
| 終了条件 | 1万回または1時間の早い方。片方だけでも指定可能。実行中の1回は中断しないため、通信にもタイムアウトを設定 |
| 条件の再現 | コールバック内では引数 `rng` を使う。例の乱数シードは 42 |
| 判定失敗 | `AssertionError` で通知。既定は即停止。`stop_on_failure=False` なら継続し、1件でも失敗があれば最終結果は失敗 |
| 通信例外 | 設定にかかわらず即停止 |
| 各回の記録 | `endurance.jsonl` に番号、経過秒、失敗、シードを保存。1ケースにつき1回の呼出しを想定 |
| 集計 | レポートの「連続試験」に累計と失敗率を表示 |

開始前にログ用の空き容量を確認します。USB 切断で出力が残る可能性があり、負荷をつないだ無人運転は検証対象外です。

<a id="evidence"></a>

## 5　結果と失敗時の証跡

| 目的 | コマンド |
|---|---|
| 模擬試験を実行してレポートを作成 | `python -m pytest -v tp --reports` |
| 既存の結果からレポートだけを再生成 | `python -m mtb.report artifacts/simulation/RUN_ID` |

`RUN_ID` は[実行フォルダ](Instrument_Manual.md#results)の名前に置き換えます。実機の結果は `artifacts/hardware/RUN_ID` を指定します。

| 確認したいこと | ファイル | 確認内容 |
|---|---|---|
| 試験全体の合否 | `report.xlsx` / `report.html` | 分類3列、操作と判定、[要求対応](#matrix)・[連続試験](#endurance)、波形、未実行の判定、後処理エラー |
| 実行時の条件 | `case.json` | 実行時点のケース仕様。[全 TP の仕様生成](tp_authoring.md) |
| 使ったソフトの版 | `environment.json` | コミットと未コミット変更の有無、Python・OS・ライブラリの版、PC 上の `pico/main.py` と設定した ELF の SHA-256。レポートの「実行環境」にも表示。**Pico や DUT で実際に動いている版の証明ではない** |
| 期待値との差 | `checks.json` | 判定ごとの条件・実測値・合否 |
| 失敗原因 | `failure.json` | 失敗理由、取得できた診断値、取得できなかった項目の `errors` |
| 失敗直前の波形 | `failure_scope` / `failure_logic`（PNG・CSV） | 試験本体が失敗した場合に、直近の取得波形を保存。再測定はしない |

### 失敗時の診断

| 対象 | 設定・取得条件 |
|---|---|
| CPU | デバッグ接続中に停止していれば状態を記録。診断のために CPU を停止することはない |
| RAM 変数 | DUT 設定の `failure_variables` に変数名を指定 |
| コアレジスタ | `failure_registers` に `pc`、`sp` などを指定。停止時に読み出す |
| 電源 | 測定値は失敗後の値 |
