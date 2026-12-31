# Saleae Logic 8 ｜ デジタル入力

既存の TP は変更不要。プロファイルの logic を logic8 ドライバに割り当てる。PC 模擬検証済み、実機未確認。

| 試験 | 配線 | 雛形 |
|---|---|---|
| [TP02](../tp/test_signals.py) 10 kHz | AD3 W1 → Logic 8 D0。DUT は外す | [logic8_ad3.json](../profiles/logic8_ad3.json) |
| [TP09](../tp/test_timer.py) 16 kHz × 16パルス | Pico GP10 → DUTタイマ入力、GP11、Logic 8 D1 に分岐。診断UARTも接続 | [logic8_pico.json](../profiles/logic8_pico.json) |
| [TP16](automation.md) 相補 PWM | 上側 → D2、下側 → D3 | [logic8_pwm.json](../profiles/logic8_pwm.json) |

[実機試験の注意](Instrument_Manual.md) に従い、電源を切って配線する。3.3 V ロジック、GND 共通。TP09 はアイドル Low を確保する。

## セットアップ

1. 同じ PC で Logic 2 を起動し、Automation の API サーバーを有効にする。既定は localhost の TCP 10430。Logic 8 を USB 接続し、手動取得を停止する。
2. リポジトリ直下で次を実行する。実機の Logic 8 だけが列挙される。

```powershell
python -m pip install -r requirements.txt -r requirements-logic8.txt
python -m hil.identify --logic8
# 該当する設定だけ初回にコピー
Copy-Item profiles/logic8_pwm.json profiles/pwm.local.json
Copy-Item profiles/logic8_ad3.json profiles/logic8_ad3.local.json
Copy-Item profiles/logic8_pico.json profiles/logic8_pico.local.json
```

3. 使う local.json の device_id に列挙された文字列を設定する。別ポートの場合は port と識別コマンドの --port を合わせる。AD3 の serial または Pico の port と uid も [機器設定手順](Instrument_Manual.md) に従って指定する。
4. 該当の配線に合わせ、以下から1つ選ぶ。TP02 は -k tp02 で絞り込む。

```powershell
python -m pytest -v tp/test_signals.py -k tp02 --rig=profiles/logic8_ad3.local.json --hardware
python -m pytest -v tp/test_complementary.py --rig profiles/pwm.local.json --dut targets/pwm.json --hardware
python -m pytest -v tp/test_timer.py --rig=profiles/logic8_pico.local.json --hardware
```

## 取得範囲

- lab.logic.capture_bit(line=0) は指定した1本の先頭区間を返す。line は 0～7。設定例は 50 MS/s、100,000点（2 ms）。rate_hz は Logic 2 が選択可能な値を指定する。
- on_armed 指定時は手動取得を開始し、50 ms 待って刺激関数を呼ぶ。機器のトリガ待機完了を保証する信号は使わない。最初の立上りの前に最大1/8窓を残す。刺激前後に別の信号が入る連続クロックには使わない。
- 取得したデジタルバイナリ v0 の遷移時刻をサンプル列へ変換する。最大100万点、1秒窓、取得全体で400万遷移まで。変換後の波形は TP から Wave.save で PNG / CSV に保存する。
- [複数チャネル同時取得](automation.md) は同じキャプチャから各信号を抽出する。プロトコルデコード、Logic Pro 8 は対象外。

[Automation API](https://docs.saleae.com/automation/api/automation/LogicDeviceConfiguration) ／ [バイナリ仕様](https://www.saleae.com/support/logic-software/saving-and-exporting-data/binary-export-format-logic-2)
