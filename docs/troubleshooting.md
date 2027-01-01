# 困ったとき

画面に出たメッセージをこのページ内で検索してください。実行結果の詳細は[結果フォルダ](Instrument_Manual.md#results)の `events.jsonl` に残ります。

**出力が止まらないときは、自動処理を待たずに機器本体で直ちに停止してください。**

## 最初に見るところ

| 表示 | 意味 | 次にすること |
|---|---|---|
| PASS | すべての判定に合格 | 模擬の合格は、実機の合格を示しません |
| FAIL | 測定はできたが、DUT の値が期待と違う | `checks.json` で期待値と実測値を比べます |
| ERROR | 試験が成立していない。配線、設定、機器の問題 | 下の表で対処を探します。DUT の不良とは限りません |
| SKIP | 実行していない | 模擬で再現できない TP などです。合格には数えません |

## 起動と設定

| メッセージ・症状 | 確認すること |
|---|---|
| `Replace example identifiers` | `local.json` に `YOUR_` が残っていないか、`--rig` のパスが正しいか |
| `is missing in the selected rig` | 選んだ TP に必要な `roles` があるか。TP01 は `awg` と `scope`、TP02 は `awg` と `logic` が必要です |
| `Unknown role, missing device, or unused device` | `roles` の参照先と `devices` の機器名が一致しているか。使わない機器は `devices` からも削除します |
| `Check driver and --hardware selection` | 実機の設定には `--hardware` を付けます。1つのファイルに実機と模擬は混在できません |
| `Select one TP file per hardware run` | 実機では TP ファイルを1つだけ指定します。ファイルごとに配線が違うためです |
| `Unknown logic signal` | `--dut` で指定した JSON の `signals` に信号名があるか |
| JSON の読込み失敗 | 最上位は `devices` と `roles` だけです。コメント、末尾の余分なカンマ、数値の桁区切りは使えません |
| 使わない機器にも接続される | `devices` に書いた機器には全台接続します。TP を絞っても減りません |
| 仮想環境を有効にできない | 各コマンドの `python` を `.\.venv\Scripts\python.exe` に置き換えます |

<a id="pico"></a>

## Pico 2 と DUT

| メッセージ・症状 | 確認すること |
|---|---|
| `Pico UID mismatch` | COM 番号と、つないだ Pico 2 が合っているか |
| `Expected pico/main.py` | Pico の版が PC 側と違います。[main.py を転送](pico_setup.md#pico-setup)し直します |
| `No Pico reply` | シリアル端末を閉じたか、`main.py` が起動しているか。USB を挿し直して識別コマンドを実行します |
| `Session expired; reconnect` / `Pico heartbeat failed` | 接続が途切れ、Pico が[出力を解除](pico_maintenance.md#stop)した可能性があります。USB を確認して試験をやり直します |
| `Pico timeout after` / `Pico output disabled after timeout` | TP に付けた[制限時間](pico_maintenance.md#timeout)を超えました。試験が固まっていないか、時間が短すぎないかを確認します |
| `GP11 feedback` | GP10 から DUT を通って GP11 に戻る線、GND、アイドル Low、[チップ版](pico_setup.md#e9)を順に確認します |
| `Missing or incomplete DUT line` | DUT の応答がありません。TX と RX、GND、115200 8N1、LF、150 ms 以内に返しているかを確認します |
| `Unexpected UART data` | DUT が命令の前に何か送信しています。起動ログなどの自発送信を止めます |
| `machine.I2CTarget required` | 対応する MicroPython が必要です。TP06・13・14 以外は、そのまま実行できます |
| `stop PWM first` | 同じ端子の PWM を停止してから操作します |
| `Incomplete sequence write` | USB の送信が途中で終わりました。再接続してやり直します |
| `DUT version missing or malformed` | DUT の `BENCH_FW_ID` と `VERSION?` の応答を確認します。照会しない場合は `read_dut_version` を外します |

## 測定器

| メッセージ・症状 | 確認すること |
|---|---|
| AD3 が開けない / `Specify full WaveForms serial number` | WaveForms の GUI を閉じたか、シリアル番号を省略せず書いたか、DWF が導入済みか |
| `AD3 requires pydwf` | `python -m pip install -r requirements.txt` を実行します |
| `DHO did not start running` | 取得前に RUN へ移りません。本体の操作画面と USB 接続を確認します。前回の波形を読まないための確認です |
| `DHO trigger timeout` | CH 表示、信号源、トリガレベルと極性を確認します。待ち時間は約5秒です |
| `Unexpected VISA device` | `resource` と `*IDN?` の型番・シリアルを照合します。別の機器なら出力しません |
| Logic 8 が見つからない / `Physical Logic 8 device_id not found` | Logic 2 の起動、API の有効化、TCP ポート（既定 10430）、`device_id` を確認します |
| `Logic 8 burst exceeds window` | `points` を増やし、取得時間を延ばします |
| `No complete samples` / `Need one complete reference period` / パルス数不足 | 先に波形を見ます。取得時間、レート、信号線、GP11 の帰還、アイドルレベルの順に確認します |
| `Non-alternating complementary signals` | 上下アームの信号が交互に切り替わっていません。配線、信号名、取得時間を確認します |
| `Select the configured DP100 preset` | 本体のプリセット番号を設定に合わせ、出力を OFF にします |
| `OFF unconfirmed` / 電源が停止しない | **本体で直ちに OFF にします。** 自動で再試行せず、負荷を外してから設定と通信を点検します |

## FW の書込みとデバッガ

| メッセージ・症状 | 確認すること |
|---|---|
| `Flashing requires --hardware` | 書込みは実機だけです。`--hardware` と実機の設定を指定します |
| `MCU ID mismatch` | 接続した MCU と `target`・`identity` が合っているか。**確認できるまで書き込みません** |
| `Flash verify failed` | 書込み後の照合に失敗しました。電源、SWD の配線と速度、保護設定を確認します。元の FW には戻っていません |
| `Set elf to the exact DUT firmware image` | 変数を読むには、DUT で動いている FW と同じビルドの ELF が必要です |

ここにないメッセージは、`events.jsonl` の直前の操作と[確認状況](status.md)を添えて [Issue](https://github.com/pekopekojun/mcu-test-bench/issues) に報告してください。COM 番号、シリアル番号、社内の情報は削除してから投稿します。
