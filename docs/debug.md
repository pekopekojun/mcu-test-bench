# USB デバッグプローブによる SWD 試験

**接続だけを確認する場合は第3節まで**です。TP15 は CPUID を読み出します。FW を書き込む場合は [Pack 書込み](automation.md#flash)、内部状態を調べる場合は [SWD 拡張 API](advanced.md#swd) を参照してください。

| プローブ | 設定例 | PC 側の準備 |
|---|---|---|
| Raspberry Pi Debug Probe、CMSIS-DAP v1/v2 | [cmsisdap.json](../profiles/cmsisdap.json) | pyOCD、必要に応じて USB ドライバ |
| SEGGER J-Link | [jlink.json](../profiles/jlink.json) | pyOCD と [J-Link Software and Documentation Pack](https://www.segger.com/downloads/jlink/) |

[TP15](../tp/test_debug.py) は共通。USB 接続し、対象 MCU とは SWD で通信する。実機での確認状況は[一覧](status.md)を参照。

## 1　配線・準備

- Pico をプローブとして使う場合は [Raspberry Pi 公式手順](https://www.raspberrypi.com/documentation/microcontrollers/debug-probe.html) に従い、ボードに合う CMSIS-DAP 対応 debugprobe ファームを使用する。通信刺激用 main.py と同時に使う場合は別の Pico を用意する。
- 初回は負荷・電力段を外す。給電を止め、対応する信号電圧と端子配列を両機器の説明書で確認する。SWDIO、SWCLK、GND、プローブで必要な VTref を接続する。ハードウェアリセットを使う構成では nRESET の接続も確認する。
- DUT は別給電。オンボードのデバッガとの競合を避け、IDE のデバッグ接続を閉じる。

## 2　USB 個体と MCU を指定する

Python 3.12 の仮想環境でリポジトリ直下から実行する。

```powershell
python -m pip install -r requirements.txt -r requirements-debug.txt
python -m pyocd list --targets
```

使うプローブの行だけ実行する。コピーは初回のみ。

| 種別 | UID の確認 | 設定ファイルの作成 |
|---|---|---|
| CMSIS-DAP | `python -m mtb.identify --debug cmsisdap` | `Copy-Item profiles/cmsisdap.json profiles/swd.local.json` |
| J-Link | `python -m mtb.identify --debug jlink` | `Copy-Item profiles/jlink.json profiles/swd.local.json` |

### コピー先の `devices.probe` を編集

| 項目 | 指定する値 |
|---|---|
| `uid` | 検出結果と完全一致する文字列。J-Link は pyOCD が返す先頭ゼロなしの表記 |
| `target` | ターゲット一覧の Name。見つからない場合は対応する CMSIS-Pack を確認。単一コアの識別だけなら `cortex_m` も候補 |
| `frequency_hz` | 既定は 1,000,000 Hz。接続が不安定なら配線を確認して周波数を下げる |
| `elf` | 変数名を使う場合に必要。例 `"build/app.elf"`。`--dut` 側でも指定可能 |

## 3　接続確認

| 確認すること | コマンド |
|---|---|
| PC での模擬動作 | `python -m pytest -v tp/test_debug.py` |
| 実機の SWD 接続 | `python -m pytest -v tp/test_debug.py --rig profiles/swd.local.json --hardware` |

**合格条件**　CPUID の上位8ビットが Arm の実装者コード `0x41` と一致すること。全32ビットの値は [ケース別の measurements.json](Instrument_Manual.md#results) に残ります。MCU 型番や FW 版の一致は判定しません。

## 4　TP 内の操作例

```python
# 32 bit 読出し。width は 8 / 16 / 32。各幅の境界に揃える。
cpuid = lab.debug.read_memory(0xE000ED00, width=32)

# 製品固有の例。異常注入後に DUT のエラーフラグを確認する。
flag = lab.debug.read_variable("uart_error")
tp.expect_equal(actual=flag, expected=1, description="UART異常フラグ")

# 必要な試験だけ明示的に呼ぶ。起動完了条件は別途確認する。
lab.debug.reset()
```

- read_variable はリトルエンディアン Arm ELF32 の .symtab から一意な 1・2・4 バイトのオブジェクトを解決する。整数として読み、符号付きは signed=True。実機に書いた FW と同一ビルドの ELF を使用する。自動照合は行わない。
- 読出しで状態が変わるレジスタ、キャッシュ、低電力状態、割込みとの競合に注意する。デバッグ接続が動作に影響する試験では外部計測を併用する。
- 接続は attach。自動保護解除・J-Link 給電制御・切断時の自動再開を無効化する。reset は pyOCD のターゲット既定方式。電源再投入とは異なる。[Pack による FW 書込み・RAM 変数操作](automation.md) は実行前に対象と設定を確認する。
- 既定の模擬プロファイルは CPUID のみ。独自 RAM 変数やリセット動作は模擬しない。

[pyOCD プローブ一覧](https://pyocd.io/docs/debug_probes.html) ／ [保護設定](https://pyocd.io/docs/security.html)
