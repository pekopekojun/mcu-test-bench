# SWD による内部状態の確認と FW の書込み

[配線](#setup) ／ [接続確認](#connect) ／ [変数・レジスタ](#variables) ／ [ブレークポイント](#breakpoint) ／ [FW の書込み](#flash)

**接続だけを確認する場合は第3節まで**です。TP15 は CPUID を読み出します。通常の TP の実行に、FW の書込みは不要です。

| プローブ | 設定例 | PC 側の準備 |
|---|---|---|
| Raspberry Pi Debug Probe、CMSIS-DAP v1/v2 | [cmsisdap.json](../profiles/cmsisdap.json) | pyOCD、必要に応じて USB ドライバ |
| SEGGER J-Link | [jlink.json](../profiles/jlink.json) | pyOCD と [J-Link Software and Documentation Pack](https://www.segger.com/downloads/jlink/) |

[TP15](../tp/test_debug.py) は共通です。USB 接続し、対象 MCU とは SWD で通信します。実機での確認状況は[一覧](status.md)を参照してください。

<a id="setup"></a>

## 1　配線・準備

- Pico をプローブとして使う場合は [Raspberry Pi 公式手順](https://www.raspberrypi.com/documentation/microcontrollers/debug-probe.html) に従い、ボードに合う CMSIS-DAP 対応 debugprobe ファームを使用します。通信刺激用 main.py と同時に使う場合は別の Pico を用意します。
- 初回は負荷・電力段を外します。給電を止め、対応する信号電圧と端子配列を両機器の説明書で確認します。SWDIO、SWCLK、GND、プローブで必要な VTref を接続します。ハードウェアリセットを使う構成では nRESET の接続も確認します。
- DUT は別給電です。オンボードのデバッガとの競合を避け、IDE のデバッグ接続を閉じます。

## 2　USB 個体と MCU を指定する

Python 3.12 の仮想環境でリポジトリ直下から実行します。

```powershell
python -m pip install -r requirements.txt -r requirements-debug.txt
python -m pyocd list --targets
```

使うプローブの行だけ実行します。コピーは初回のみです。

| 種別 | UID の確認 | 設定ファイルの作成 |
|---|---|---|
| CMSIS-DAP | `python -m mtb.identify --debug cmsisdap` | `Copy-Item profiles/cmsisdap.json profiles/swd.local.json` |
| J-Link | `python -m mtb.identify --debug jlink` | `Copy-Item profiles/jlink.json profiles/swd.local.json` |

### コピー先の `devices.probe` を編集

| 項目 | 指定する値 |
|---|---|
| `uid` | 検出結果と完全一致する文字列。J-Link は pyOCD が返す先頭ゼロなしの表記 |
| `target` | ターゲット一覧の Name。見つからない場合は[対応する CMSIS-Pack](#flash) を確認。単一コアの識別だけなら `cortex_m` も候補 |
| `frequency_hz` | 既定は 1,000,000 Hz。接続が不安定なら配線を確認して周波数を下げる |
| `elf` | 変数名を使う場合に必要。例 `"build/app.elf"`。`--dut` 側でも指定可能 |

<a id="connect"></a>

## 3　接続確認

| 確認すること | コマンド |
|---|---|
| PC での模擬動作 | `python -m pytest -v tp/test_debug.py` |
| 実機の SWD 接続 | `python -m pytest -v tp/test_debug.py --rig profiles/swd.local.json --hardware` |

**合格条件**　CPUID の上位8ビットが Arm の実装者コード `0x41` と一致することです。全32ビットの値は [ケース別の measurements.json](Instrument_Manual.md#results) に残ります。MCU 型番や FW 版の一致は判定しません。

<a id="variables"></a>

## 4　変数・レジスタを読み書きする

`--dut` の JSON の `elf` に、実行中の FW と一致する Arm ELF32 / AXF（リトルエンディアン）を指定します。周辺レジスタを読むときは、`svd` に対象 MCU の CMSIS-SVD ファイルも指定します。

```python
# 32 bit 読出し。width は 8 / 16 / 32。各幅の境界に揃える。
cpuid = lab.debug.read_memory(0xE000ED00, width=32)

# 製品固有の例。異常注入後に DUT のエラーフラグを確認する。
flag = lab.debug.read_variable("uart_error")
tp.expect_equal(actual=flag, expected=1, description="UART異常フラグ")

# 構造体のメンバー、連続した領域、SVD の周辺レジスタ。
status = lab.debug.read_variable("motor.status.error")
samples = lab.debug.read_block(0x20000000, 64)
control = lab.debug.read_register("USART1.CR1")

# 値がそろうまで待つ。仕様一覧に判定として載せるときは tp.wait_until を使う。
lab.debug.wait_variable("ready", expected=1, timeout_ms=500)

# CPU を止めている間に書き換える。
with lab.debug.halted():
    lab.debug.write_variable("adc_buffer[3]", 123)

# 必要な試験だけ明示的に呼ぶ。起動完了条件は別途確認する。
lab.debug.reset()
```

| 対象 | できること | 対象外 |
|---|---|---|
| 変数 | 単独の変数、構造体、固定長の1次元配列。末端は 1・2・4 バイトの整数として扱います。符号付きは `signed=True` | ビットフィールド、ポインタ参照 |
| ブロック読出し | 最大 1 MiB。アドレスは対象に合わせて変えます | — |
| レジスタ（SVD） | `周辺回路名.レジスタ名` で指定。周辺回路単位の派生（derivedFrom）に対応 | レジスタ単位の派生、クラスタ、配列 |
| 変数の書込み | 書込み可能な RAM にある、境界のそろった 1・2・4 バイトの整数 | Flash、周辺レジスタ |
| CPU のレジスタ | `read_register("pc")` など。CPU の停止中だけ | — |

- 変数名は、ELF の `.symtab` にある一意なシンボルから探します。構造体と配列には DWARF 型情報も必要です。
- 周辺レジスタは、読出しに副作用がないことを対象のマニュアルでも確認します。
- `halted()` は、ブロックの間だけ CPU を止めます。元が実行中だった場合に再開します。個別に操作するときは `halt()` と `resume()` を使います。
- `expect_variable` は、不一致なら TP を失敗にしますが、判定をレポートに残しません。記録する判定には `tp.expect_equal` か `tp.wait_until` を使います。

| 操作・状態 | 条件と注意 |
|---|---|
| ELF | 実機に書いた FW と同じビルドのものを使います。**一致は自動では確認しません** |
| 読出し | 読むだけで状態が変わるレジスタ、キャッシュ、低電力状態、割込みとの競合に注意します。デバッグ接続が動作に影響する試験では、外部計測を併用します |
| 接続 | 動作中の MCU に後から接続します（attach）。自動の保護解除、J-Link からの給電、切断時の自動再開は無効です |
| `reset` | pyOCD のターゲット既定方式です。電源の入れ直しとは異なります |
| 模擬 | CPUID だけを返します。独自の RAM 変数やリセット動作は模擬しません |

<a id="breakpoint"></a>

## 5　ブレークポイントで止める

```python
with lab.debug.breakpoint("HardFault_Handler") as address:
    lab.debug.resume()
    pc = lab.debug.wait_breakpoint(address, timeout_ms=1000)
    context = lab.debug.fault_context()
```

上は、停止中の MCU で例外をわざと発生させる試験の例です。

- ハードウェアブレークポイントは終了時に解除します。**停止位置に達した後、CPU は止まったままです。** タイムアウトしても実行は止まりません。
- 記録するのは、停止位置の PC、LR、SP、xPSR、MSP、PSP、例外番号です。スタックから障害の発生元をたどる処理は行いません。
- TP が失敗したときも、停止状態なら `failure.json` に記録します。

<a id="flash"></a>

## 6　CMSIS-Pack で FW を書き込む

MCU メーカーから入手した信頼できる Device Family Pack（DFP、拡張子 .pack）を使います。Pack 内の対象型番の定義と Flash アルゴリズム（FLM）を pyOCD で使用します。自動ではダウンロードしません。Pack の中に対象領域用の FLM がない場合は書き込めません。

[配線とプローブの指定](#setup)を確認し、負荷と電力段を外します。以下は PowerShell と CMSIS-DAP の例です。J-Link の場合は `cmsisdap` を `jlink` に変更します。すでに [TP15](#connect) でプローブを設定した場合は `profiles/swd.local.json` を再利用します。コピーし直さないでください。

`mtb.flash` の引数は実際の .pack パスに置き換えます。このコマンド単体は型番の一覧表示だけを行います。

```powershell
python -m pip install -r requirements.txt -r requirements-debug.txt
python -m mtb.identify --debug cmsisdap
python -m mtb.flash "C:/Packs/Vendor.Device_DFP.1.0.0.pack"
```

初めて使うファイルだけをコピーします。

```powershell
Copy-Item profiles/cmsisdap.json profiles/swd.local.json
Copy-Item targets/board.example.json targets/board.local.json
```

個別設定は Git 管理外の `*.local.json` に保存します。

| 項目 | 設定方法 |
|---|---|
| rig の devices.probe.uid | USB プローブの UID に完全一致させる |
| DUT の target | 上で一覧表示した対象品種名。rig の target より優先 |
| pack | ローカルの .pack ファイル。パスは絶対パスか実行ディレクトリ基準 |
| elf | リンク済み Arm ELF32 / AXF（リトルエンディアン）。HEX / BIN は対象外 |
| svd | [周辺レジスタの読出し](#variables)に使用するローカルファイル（任意） |
| identity.address | MCU のマニュアルで確認した、32 bit で安全に読めるデバイス ID レジスタのアドレス |
| identity.mask / value | `(読出し値 & mask) == value` で照合。16進数は JSON 文字列で指定 |

プローブ UID、CPU の CPUID、MCU のデバイス ID は別の値です。ID が複数品種で共通の場合は個別品種まで識別できません。実装品種、容量、リンク先、保護領域は実行前に確認します。

**次のコマンドは Flash の内容を変更します。**

```powershell
python -m pytest -v tp/test_debug.py --hardware --rig profiles/swd.local.json --dut targets/board.local.json --flash-fw --reports
```

書込みを省く場合は `--flash-fw` を外します。TP15 単体の判定は CPUID の実装者コードのみです。

このコマンドは次の順に動きます。

1. 指定 DFP の型番を選択します。同名の組込みターゲットより優先します。
2. ELF のデータを持つ全 PT_LOAD の物理アドレスが FLM のある Flash 領域内か確認します。RAM 宛て、重複、ID 不一致などは書込み前に中止します。
3. CPU を停止し、セクタ消去方式で書き込みます。自動保護解除は無効です。**途中で止まっても、元の FW には戻りません。**
4. リセットして停止し、対象データを全バイト読み戻します。一致後に再開します。失敗時は後続の lab 試験も中止します。

Pack と ELF の SHA-256、読出し ID、対象範囲、照合完了は最初の TP の events.jsonl で追跡できます。実機対応範囲は対象 DFP と pyOCD に依存します。[pyOCD の Pack 対応](https://pyocd.io/docs/target_support.html)

## 参照資料

[pyOCD プローブ一覧](https://pyocd.io/docs/debug_probes.html) ／ [保護設定](https://pyocd.io/docs/security.html)
