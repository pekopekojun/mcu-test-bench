# 変更履歴

## 未リリース

- DHO の現在値表示を共通 GUI に移しました。削除した基板資料と単独ツールは [復元用タグ](https://github.com/pekopekojun/mcu-test-bench/tree/before-archive-cleanup) から取得できます。

- TP に実行方法を統一しました。Pico 単体の確認は TP07・TP19・TP20、診断コマンド A・B の模擬検査は checks で実行します。

- Pico と PC の端子定義の一致を検査し、UART と SPI の入力判定を共通化しました。
- ベンチの基本部品を mtb に移し、模擬 Pico の処理を命令ごとに分けました。インポート先は mtb.bench です。

## PR #16

- 測定値の判定と USB の遅延応答処理を修正し、PC で実行できる検査と試験作成ガイドを追加しました。
