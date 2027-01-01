# Saleae Logic 8 ｜ デジタル入力

既存の TP は変更不要です。機器設定の `logic` の担当を `logic8` ドライバに変えるだけで使えます。実機での確認状況は[一覧](status.md)を参照してください。

| 試験 | 配線 | 雛形 |
|---|---|---|
| [TP02](../tp/test_signals.py) 10 kHz | AD3 W1 → Logic 8 D0。DUT は外す | [logic8_ad3.json](../profiles/logic8_ad3.json) |
| [TP09](../tp/test_timer.py) 16 kHz × 16パルス | Pico GP10 → DUTタイマ入力、GP11、Logic 8 D1 に分岐。診断UARTも接続 | [logic8_pico.json](../profiles/logic8_pico.json) |
| [TP16](automation.md#pwm) 相補 PWM | 上側 → D2、下側 → D3 | [logic8_pwm.json](../profiles/logic8_pwm.json) |

[実機試験の注意](Instrument_Manual.md) に従い、電源を切って配線します。3.3 V ロジック、GND 共通です。TP09 はアイドル Low を確保します。

## セットアップ

1. 同じ PC で Logic 2 を起動し、Automation の API サーバーを有効にします。既定は localhost の TCP 10430 です。Logic 8 を USB 接続し、手動取得を停止します。
2. リポジトリ直下で次を実行します。実機の Logic 8 だけが列挙されます。

```powershell
python -m pip install -r requirements.txt -r requirements-logic8.txt
python -m mtb.identify --logic8
```

3. 下表から1行だけ選び、初回にコピーします。既存の設定を上書きしないようにしてください。

| TP | PowerShell で実行するコマンド | 取得点数と時間（50 MS/s） |
|---|---|---|
| TP02 | `Copy-Item profiles/logic8_ad3.json profiles/logic8_ad3.local.json` | 100,000 点、2 ms |
| TP09 | `Copy-Item profiles/logic8_pico.json profiles/logic8_pico.local.json` | 100,000 点、2 ms |
| TP16 | `Copy-Item profiles/logic8_pwm.json profiles/logic8_pwm.local.json` | 10,000 点、0.2 ms |

4. コピー先の `devices.analyzer.device_id` に検出した文字列を設定します。別ポートの場合は `port` と識別コマンドの `--port` を合わせます。TP02 では [AD3 の serial](rig.md#ad3)、TP09 では [Pico 2 の port と uid](rig.md#pico) も設定します。
5. 配線を確認し、該当する試験だけを実行します。

| TP | 実機での実行コマンド |
|---|---|
| TP02 | `python -m pytest -v tp/test_signals.py -k tp02 --rig profiles/logic8_ad3.local.json --hardware` |
| TP09 | `python -m pytest -v tp/test_timer.py --rig profiles/logic8_pico.local.json --hardware` |
| TP16 | `python -m pytest -v tp/test_complementary.py --rig profiles/logic8_pwm.local.json --dut targets/pwm.json --hardware --reports` |

## 取得範囲

- lab.logic.capture_bit(line=0) は指定した1本の先頭区間を返します。line は 0～7 です。rate_hz は Logic 2 が選択可能な値を指定します。
- on_armed 指定時は手動取得を開始し、50 ms 待って刺激関数を呼びます。機器のトリガ待機完了を保証する信号は使いません。最初の立上りの前に最大1/8窓を残します。刺激前後に別の信号が入る連続クロックには使いません。
- 取得したデジタルバイナリ v0 の遷移時刻をサンプル列へ変換します。最大100万点、1秒窓、取得全体で400万遷移までです。変換後の波形は TP から Wave.save で PNG / CSV に保存します。
- [複数チャネル同時取得](automation.md) は同じキャプチャから各信号を抽出します。プロトコルデコード、Logic Pro 8 は対象外です。

[Automation API](https://docs.saleae.com/automation/api/automation/LogicDeviceConfiguration) ／ [バイナリ仕様](https://www.saleae.com/support/logic-software/saving-and-exporting-data/binary-export-format-logic-2)
