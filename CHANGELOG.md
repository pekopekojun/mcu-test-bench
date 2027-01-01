# 変更履歴

## 未リリース

- 同時 High の検出と `lab.debug.wait_variable` の判定が、レポートで別の操作の行に表示されることがある問題を直しました（#42）。
- 波形の時間測定の単位を ns にそろえました（#38）。`measure_delay`・`measure_period`・`measure_width` の結果は、`max_us` などから `max_ns` などに変わりました。重複していた `widths_ns`・`jitter_ns`・`deadtime_ns` と、判定がレポートに残らない `lab.debug.expect_variable` を削除しました。書き換え方は [#38](https://github.com/pekopekojun/mcu-test-bench/issues/38) にあります。
- 使われていない `sim_pico` ドライバを削除しました（#39）。模擬には `sim` を使います。
- CI は、PR と `main` への push で動きます（#40）。
- Pico 2 の機器設定を `profiles/pico.json` にまとめ、`pico_faults.json`・`pico_io.json`・`pico_virtual.json` を削除しました（#35）。作成済みの `*.local.json` はそのまま使えます。I²C に対応しない MicroPython でも、設定を書き換えずに接続できます。
- 資料をテーマ別にまとめました（#36）。SWD は `debug.md`、時間測定は `timing.md`、Pico 2 の入出力は `pico_io.md`、実行と結果は `automation.md` です。`advanced.md` は削除しました。
- PC 側の Pico 通信層を整理しました（#37）。模擬 Pico は `mtb/sim_pico.py` にあります。TP から使う API と `pico/main.py` は変わりません。
- 資料を目的別に整理しました。README に読む順番を置き、Pico の資料を「初期設定」「DUT の接続」「停止時の動作・版管理」に分け、治具の資料を使い方と設計に分けました。対処は「困ったとき」に集めました（#30～#34）。
- 説明スライド、設計資料、配線カードの HTML を現在の機能に合わせました。説明スライドはスマートフォンでも読めます。配線カードに TP19・TP20 と機器設定のファイル名を加えました。
- GUI の資料に模擬モードの画面を加えました。画像は `checks/capture_gui.py` で更新します。
- 帰還の判定、TP ごとの制限時間、FW 版の検査を改善しました（#22～#27）。R5～R19 の標準実装は 0 Ω です（#1）。

- DHO の現在値表示を共通 GUI に移しました。削除した基板資料と単独ツールは [復元用タグ](https://github.com/pekopekojun/mcu-test-bench/tree/before-archive-cleanup) から取得できます。

- TP に実行方法を統一しました。Pico 単体の確認は TP07・TP19・TP20、診断コマンド A・B の模擬検査は checks で実行します。

- Pico と PC の端子定義の一致を検査し、UART と SPI の入力判定を共通化しました。
- ベンチの基本部品を mtb に移し、模擬 Pico の処理を命令ごとに分けました。インポート先は mtb.bench です。

## PR #16

- 測定値の判定と USB の遅延応答処理を修正し、PC で実行できる検査と試験作成ガイドを追加しました。
