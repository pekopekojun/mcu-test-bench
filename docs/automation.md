# MCU の切替えと試験の自動実行

Python 3.12、リポジトリ直下で実行。以下は PC 模擬検証済み、実機未確認。

| 設定 | 記載する内容 | 例 |
|---|---|---|
| `--rig` | USB 機器の個体、役割、測定条件 | [CMSIS-DAP](../profiles/cmsisdap.json)・[J-Link](../profiles/jlink.json) |
| `--dut` | MCU 型番、Pack、FW、信号名、共通処理 | [SWD 用](../targets/board.example.json)・[信号名のみ](../targets/pwm.json) |
| `--hardware` | 明示した実機構成を使用 | 実機は TP ファイルを1つ選択 |
| `--flash-fw` | 最初の lab 初期化時に1回だけ書込み | 既定は無効。実機限定 |
| `--requirements-json` | 要求 ID 一覧 | [例](../targets/requirements.example.json) |
| `--reports` | 試験終了時に Excel と HTML を出力 | 実機・模擬共通 |

## 1　ローカルの CMSIS-Pack で FW を書き込む

MCU メーカーから入手した信頼できる Device Family Pack（DFP、拡張子 .pack）を使う。Pack 内の対象型番の定義と Flash アルゴリズム（FLM）を pyOCD で使用する。自動ダウンロードなし。Pack の中に対象領域用の FLM がない場合は書き込めない。

[SWD の配線・プローブ選択](debug.md)を確認し、負荷と電力段を外す。以下は PowerShell と CMSIS-DAP の例。J-Link の場合は cmsisdap を jlink に変更する。

```powershell
python -m pip install -r requirements.txt -r requirements-debug.txt
python -m hil.identify --debug cmsisdap
python -m hil.flash "C:/Packs/Vendor.Device_DFP.1.0.0.pack"
Copy-Item profiles/cmsisdap.json profiles/swd.local.json
Copy-Item targets/board.example.json targets/board.local.json
```

3行目は実際の .pack パスに置き換える。プローブなしで型番を一覧表示できる。コピーは初回だけ。個別設定は Git 管理外の *.local.json に保存する。

| 項目 | 設定方法 |
|---|---|
| rig の devices.probe.uid | USB プローブの UID に完全一致させる |
| DUT の target | 上で一覧表示した対象品種名。rig の target より優先 |
| pack | ローカルの .pack ファイル。パスは絶対パスか実行ディレクトリ基準 |
| elf | リンク済み Arm ELF32 / AXF（リトルエンディアン）。HEX / BIN は対象外 |
| svd | [周辺レジスタ読出し](advanced.md)に使用するローカルファイル（任意） |
| identity.address | MCU のマニュアルで確認した、32 bit で安全に読めるデバイス ID レジスタのアドレス |
| identity.mask / value | `(読出し値 & mask) == value` で照合。16進数は JSON 文字列で指定 |

プローブ UID、CPU の CPUID、MCU のデバイス ID は別の値。ID が複数品種で共通の場合は個別品種まで識別できない。実装品種、容量、リンク先、保護領域は実行前に確認する。

**次のコマンドは Flash の内容を変更する。**

```powershell
python -m pytest -v tp/test_debug.py --hardware --rig profiles/swd.local.json --dut targets/board.local.json --flash-fw --reports
```

書込みを省く場合は `--flash-fw` を外す。TP15 単体の判定は CPUID の実装者コードのみ。

1. 指定 DFP の型番を選択。同名の組込みターゲットより優先する。
2. ELF のデータを持つ全 PT_LOAD の物理アドレスが FLM のある Flash 領域内か確認する。RAM 宛て、重複、ID 不一致などは書込み前に中止する。
3. CPU を停止し、セクタ消去方式で書き込む。自動保護解除は無効。中断時のロールバックはない。
4. リセットして停止し、対象データを全バイト読み戻す。一致後に再開。失敗時は後続の lab 試験も中止する。

Pack と ELF の SHA-256、読出し ID、対象範囲、照合完了は最初の TP の events.jsonl で追跡できる。実機対応範囲は対象 DFP と pyOCD に依存する。[pyOCD の Pack 対応](https://pyocd.io/docs/target_support.html)

## 2　共通処理・RAM 変数・条件待ち

各 TP の lab 初期化時に `reset_before`（既定 false）、`settle_ms`（既定 0）の順で実行する。`resume_after`（既定 false）は TP の後処理で CPU を再開する。失敗時も再開するため、停止保持が必要なら false のまま使う。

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

- halted() はブロックの間だけ停止し、元が実行中の場合に再開する。個別操作は halt() / resume()、停止中のレジスタ読出しは read_register("pc") を使う。
- 変数名は同一ビルドの ELF の .symtab から解決。書込みは整列済みで書込み可能な RAM の 1・2・4 バイト整数用。符号付きなら signed=True。模擬プローブは CPUID 読出し専用。
- wait_until は独立した文にし、制限時間と説明をリテラルで記載。PC が条件成立を確認した時間を記録する。コールバック自体の中断は行わない。µs 単位の応答時間は波形から測る。

## 3　相補 PWM の同時取得

[TP16](../tp/test_complementary.py) はアクティブ High の 20 kHz 相補 PWM が対象。電力段を外し、上側を D2、下側を D3、GND を共通接続する。入力定格と論理レベルを事前に確認する。端子を変える場合は [信号名設定](../targets/pwm.json) をコピーし、signals を編集する。

[AD3](../profiles/ad3_pwm.json) または [Logic 8](../profiles/logic8_pwm.json) を profiles/pwm.local.json にコピーして USB 個体を指定する。Logic 8 は [Logic 2 の準備](logic8.md) も必要。

```powershell
python -m pytest -v tp/test_complementary.py --hardware --rig profiles/pwm.local.json --dut targets/pwm.json --reports
```

targets/pwm.json は信号名だけの設定。実機と模擬の選択は --hardware と --rig で決まる。書込みも同じ実行内で行う場合は rig の devices と roles に debug プローブを追加し、完全な DUT 設定を使用する。

```python
pair = lab.logic.capture(signals=["PWM_U", "PWM_UN"])
pair.save(evidence_dir, "pwm_pair", caption="上下アームの相補PWM")
```

| API | 測定内容 |
|---|---|
| pair.widths_ns("PWM_U") | High 幅の配列。high=False で Low 幅 |
| pair.jitter_ns("PWM_U") | 立上り周期の最大値と最小値の差 |
| pair.delays_ns("PWM_U", "PWM_UN") | 立上りから相手側の次の立上りまで |
| pair.phase_deg("PWM_U", "PWM_UN") | 同一周期の信号間の平均遅れ角 |
| pair.deadtimes_ns("PWM_U", "PWM_UN") | 上側の立下りから下側の立上りまで。逆方向は引数を交換 |

TP16 の設定例は 950～1050 ns、サンプル間隔 50 ns 以下。両方向の最短・最長を判定し、同時 High や交互に切り替わらない波形も検出する。測定窓外やサンプル間の重なりは判定できない。閾値と時間分解能は対象仕様に合わせる。

## 4　結果と失敗時の証跡

```powershell
python -m pytest -v tp --reports
python -m hil.report artifacts/simulation/RUN_ID
```

2行目は既存の実行結果から再生成する場合のみ。RUN_ID は実行終了時に表示されたディレクトリ名に置き換える。実機は artifacts/hardware/ 配下。

| 確認したいこと | ファイル | 確認内容 |
|---|---|---|
| 試験全体の合否 | `report.xlsx` / `report.html` | 分類3列、操作と判定、[要求対応・連続試験](advanced.md)、波形、未実行の判定、後処理エラー |
| 実行時の条件 | `case.json` | 実行時点のケース仕様。[全 TP の仕様生成](tp_authoring.md) |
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
