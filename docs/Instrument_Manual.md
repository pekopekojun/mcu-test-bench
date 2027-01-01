# 測定器操作説明書｜MCU Test Bench

**対象**　Windows／PowerShell、Python 3.12。既存のテストプログラム（TP）から測定器を操作する手順です。実機での確認状況は[一覧](status.md)にあります。

| やりたいこと | 必要な機器 | 操作例 |
|---|---|---|
| 手動で動作確認する | 模擬または USB 接続 | [測定器チェック GUI](gui.md) |
| 初めて波形を測る | Analog Discovery 3（AD3）1台 | [矩形波・直流・クロック](#ad3) |
| オシロを外付けに替える | AD3 ＋ RIGOL DHO800/900 系 | [単発取得](#dho) |
| デジタル信号を測る | Saleae Logic 8 ＋ AD3 または Pico | [ロジアナ](#logic8) |
| 電圧を設定して読み戻す | RIGOL DP832 / DP832A | [電源単体](#power) |
| USB HID で電源を操作する | ALIENTEK DP100 | [DP100 単体](#dp100) |
| 通信・パルスを試す | Pico 2、必要に応じて DUT | [通信・異常注入](#pico) |
| GPIO・ADC・PWM を使う | Pico 2 | [入出力とシーケンス](pico_io.md) |
| 相補 PWM・応答時間を測る | AD3 または Logic 8 | [相補 PWM](automation.md#pwm) ／ [応答時間](advanced.md#timing) |
| FW を書き込む | CMSIS-DAP / J-Link | [Pack 書込み](automation.md) |
| SWD で CPU・RAM を読む | CMSIS-DAP / J-Link | [TP15 接続手順](debug.md) |
| 波形・実測値を確認する | PC | [結果とトラブル対処](#results) |

**初回の推奨順**　PC 模擬 → AD3 単体の TP01 → 保存画像を確認 → 必要な機器を追加。

## 1　PC の準備

[README の初回手順](../README.md#start)で Python 環境を用意し、機器を接続せずに TP01 の模擬結果を確認します。以降の手順も同じ PowerShell で、リポジトリ直下から実行します。

| 操作 | 実機との通信 |
|---|---|
| `python -m pytest tp` | 既定は PC 模擬。配線不要 |
| `python -m mtb.identify` ＋ 機器別の引数 | USB 機器の識別。Pico 2 には確認コマンドを送信 |
| `python -m pytest tp/… --hardware --rig …` | 設定にある機器を実際に操作。配線に合う TP ファイルを1つ指定 |

`-k tp01` はファイル内の試験を絞り、`--reports` は Excel・HTML を追加します。

### 実機を使う前のチェック

- [ ] モータ、インバータ、負荷を外す。本書では信号 GND を共有できる 3.3 V ロジック回路に限定する。
- [ ] 配線変更前に出力を OFF にし、給電を止める。出力同士を接続しない。片側だけ無給電の状態で信号を印加しない。
- [ ] 接地型オシロのグランドリードは接地できる基準点にだけ接続する。電力段や浮いた電位には接続しない。[DHO800 取扱説明書](https://au.rigol.com/Images/DHO800_UserGuide_EN_tcm7-5920.pdf#page=15)
- [ ] 使うチャネル、入出力方向、定格、電圧・電流上限、手動停止方法を確認する。同じ機器を他のソフトや別の試験から操作しない。

### 接続設定の作り方

機器別の必須項目・既定値・設定範囲は[測定器設定 JSON リファレンス](rig.md)を参照してください。

1. 各節の Copy-Item は初回のみ実行します。既に設定済みの local.json は上書きしないでください。
2. コピーしたファイルをテキストエディタで開き、YOUR_ で始まる値、サンプルの COM 番号を実機に置き換えます。JSON にコメントは書けません。
3. devices は機器の一覧、roles は用途の割当です。**devices に書いた機器は全台接続**されます。どの役割にも使わない機器だけを `devices` から削除します。
4. `--rig` には編集した `profiles/機器名.local.json` を指定します。試験対象（DUT）の信号名や MCU 型番が必要な場合は `--dut` で[ボード設定](automation.md)を指定します。

<a id="ad3"></a>

## 2　AD3 で波形を生成・測定する

**準備**　WaveForms と DWF ライブラリをインストールし、WaveForms で実機を認識できることを確認したら GUI を閉じます。DUT（試験対象）は外します。

```powershell
python -m mtb.identify --ad3
Copy-Item profiles/ad3.json profiles/ad3.local.json
```

出力されたシリアル番号全体を discovery.serial に転記します。初回は channel=1、output=1、max_v=3.3、points=4096、rate_hz=2000000 を使用します。

以下は通常リード用です。[BNC 拡張ボード](../hardware/ad3.md)では TP01・03 は W1 と CH1 を同軸で直結し、TP02 は BNC の W1 を DIO0 と GND に接続します。

| TP | 電源を切って接続 | 自動操作 | 合格範囲 |
|---|---|---|---|
| TP01 | W1 → 1+、1− → GND | 0～3.3 V の矩形波を生成・取得 | 15,840～16,160 Hz、Duty 24～26% |
| TP02 | W1 → DIO0 | 10 kHz、Duty 50% を生成・取得 | 9,900～10,100 Hz |
| TP03 | W1 → 1+、1− → GND | 1.65 V を出力し平均値を測定 | 1.60～1.70 V |

```powershell
python -m pytest -v tp/test_signals.py -k tp01 --rig=profiles/ad3.local.json --hardware --reports
```

**確認**　[結果フォルダ](#results)の TP01 にある `scope_pwm.png` と `scope_pwm.csv` を開き、クリップや欠落がなく約 62.5 µs ごとに立ち上がることを確認します。TP02、TP03 は配線に合わせて -k の番号を変更します。

**コードの読み方**　以下の Python 例は TP 関数内で使う抜粋です。lab は pytest が渡します。保存する場合は TP の引数に evidence_dir も指定します。

```python
with lab.awg.square(frequency_hz=16_000, duty_percent=25, low_v=0, high_v=3.3):
    wave = lab.scope.capture()
wave.save(evidence_dir, "scope_pwm", caption="PWM波形")
pwm = wave.pwm(threshold=1.65, hysteresis=0.2)
tp.expect_range(actual=pwm.frequency_hz, minimum=15840, maximum=16160,
                unit="Hz", description="PWM周波数")
```

- with の中で出力・取得し、抜けると出力停止処理が走ります。直流は `with lab.awg.dc(voltage_v=1.65):` を使います。
- 時間窓の目安は points ÷ rate_hz。上記は約 2.048 ms。遅い信号で周期不足なら点数を増やすかレートを下げます。解析には実際の取得レートを使います。

<a id="dho"></a>

## 3　RIGOL オシロで TP01 を測る

発生器は AD3 のまま、波形入力だけを DHO に替えます。対応型番は [README](../README.md) に記載しています。

### RIGOL 共通の接続確認（オシロ・電源）

VISA ランタイムを導入し、PC と機器の USB DEVICE 端子を接続します。電源は出力 OFF を確認します。

```powershell
python -m mtb.identify --visa
```

このコマンドで USB 接続の VISA 機器を列挙します。VISA ツールで対象機器に `*IDN?` を送信し、応答と設定を照合します。

| 確認・設定項目 | 参照する値 |
|---|---|
| 型番 | 応答の第2項目。対象機種と一致することを確認 |
| `serial` | 応答の第3項目 |
| `resource` | 通常は `"USB"`。USB アドレス内のシリアルが異なる場合は列挙されたアドレス全体 |

接続後も型番と `serial` を照合します。

現在値だけを読むには、[DHO 単体の設定](../profiles/dho.json) を profiles/dho.local.json にコピーして serial と channel を設定し、[GUI](gui.md) で「DHO の現在値を読む」を選びます。周波数と正デューティの生値を表示します。取得開始やトリガ操作は行いません。停止中は以前の値が返るため、TP の合否判定には使いません。

### AD3 ＋ DHO の2台で実行

```powershell
Copy-Item profiles/mixed.json profiles/dho.local.json
```

コピー先を次の構成にします。Pico を使わないので bridge と関連する役割を除いています。

```json
{
  "devices": {
    "discovery": {"driver": "ad3", "serial": "YOUR_AD3_SERIAL", "max_v": 3.3},
    "oscilloscope": {"driver": "rigol_dho", "resource": "USB", "serial": "YOUR_DHO_SERIAL", "channel": 1}
  },
  "roles": {"awg": "discovery", "scope": "oscilloscope"}
}
```

1. W1 を CH1 のプローブ先端、回路の接地基準をプローブの GND に接続します。
2. DHO で CH1 表示を ON、DC 結合、プローブ倍率を実物に合わせます。0～3.3 V が収まり、横方向に 5～10 周期見えるようにします。
3. トリガ源 CH1、立上り、約 1.65 V に設定します。これらは本体で設定する項目です。
4. 次のコマンドで単発取得します。

```powershell
python -m pytest -v tp/test_signals.py -k tp01 --rig=profiles/dho.local.json --hardware
```

**確認**　終了時は DHO が STOP。通常表示メモリの波形が scope_pwm.png に保存されます。連続表示に戻すときは本体で RUN にします。一定電圧でエッジがない TP03 には AD3 を使います。

<a id="logic8"></a>

## 4　Saleae Logic 8 で測る

[Logic 8 の接続・実行手順](logic8.md)で、TP02（AD3 のクロック）、TP09（Pico のパルス）、TP16（相補 PWM）から選びます。TP02 では logic_clock.png の周期が約 100 µs であることも確認します。

<a id="power"></a>

## 5　DP832 / DP832A の出力を確認する

**無負荷の単体試験です。DUT は接続しません。** 専用 CH1 の出力を OFF にし、トラッキングとタイマを無効にします。第3節の VISA 確認を行います。

```powershell
Copy-Item profiles/power.json profiles/power.local.json
```

supply.resource は USB のまま、supply.serial に電源のシリアルを入力します。channel=1、max_v=3.3、max_a=0.1 を確認します。設定ファイルは上限、TP が実際の指令値です。

```powershell
python -m pytest -v tp/test_power.py -k tp08 --rig=profiles/power.local.json --hardware
```

```python
from time import sleep

with lab.power.supply(voltage_v=3.3, current_limit_a=0.1):
    sleep(0.5)
    actual_v = lab.power.measure_voltage_v()
tp.expect_range(actual=actual_v, minimum=3.2, maximum=3.4,
                unit="V", description="無負荷時の出力電圧")
```

**確認**　電源自身の読出しが 3.2～3.4 V、終了後は本体表示で CH1 が OFF。外部電圧計による校正は別途必要です。通信断や強制終了時は自動停止を前提にせず、直ちに本体で出力を停止してください。

<a id="dp100"></a>

### 5.1　ALIENTEK DP100（USB HID）

**初回は無負荷で実施。** 公開された通信解析例に基づく試作ドライバです。実機・ファームウェアごとの互換性は未確認です。

1. DUT と負荷を外し、DP100 に給電します。出力 OFF、起動時の自動出力 OFF を確認します。
2. **PC と接続する前に** DP100 の USB-A をスレーブモード（USBD）に設定します。USBH は給電側になるため PC に接続しません。USBD 表示を確認してからメーカー指定の通信ケーブルで接続します。
3. 試験専用プリセットを本体で選びます。例は P9 です。**選択したプリセットの電圧・電流設定は変更され、終了後も元に戻しません。** OVP・OCP は読み取った値を維持します。試験中は本体設定を変更せず、他の制御ソフトは終了してください。
4. DP100 は1台だけ接続し、次のコマンドで識別します。VISA は不要です。

```powershell
python -m pip install -r requirements-dp100.txt
python -m mtb.identify --dp100
Copy-Item profiles/dp100.json profiles/dp100.local.json
```

5. 表示された serial（機器情報の4バイトを受信順に16進表示）と preset を設定ファイルに転記します。output が False であることを確認します。識別できない場合は実行を中止してください。
6. max_v=3.3、max_a=0.1 のまま TP08 を実行します。出力操作中は本体を監視します。

```powershell
python -m pytest -v tp/test_power.py -k tp08 --rig=profiles/dp100.local.json --hardware
```

**確認**　電源の電圧読出しが 3.2～3.4 V、終了後は本体で OFF を確認します。通信断や OFF unconfirmed の場合は本体で直ちに出力停止を確認してください。自動停止の保証はありません。

- 電圧は 10 mV、電流は 1 mA 刻み。フレームワーク共通上限は 5 V、3 A。各設定ファイルの上限も適用します。
- 電圧取得時に電流も読み取り、ケース別 events.jsonl の measured_mV と measured_mA に記録します。DP100 固有の電流取得は lab.power.measure_current_a() です。
- USB HID の VID/PID は 2E3C:AF01。識別、プリセット、出力状態、応答長、CRC が合わない場合は確認を省略せず、機種・FW・通信モードを確認してください。
- [本体取扱説明書 §4.2](https://akizukidenshi.com/goodsaffix/DP100_manual.pdf) ／ [HID 通信の解析例](https://www.weigu.lu/other_projects/python_coding/dp100_manipulator/index.html)

<a id="pico"></a>

## 6　Pico 2 で通信とパルスを操作する

1. [Pico の初期設定](pico_setup.md#pico-setup) に従い、専用ボードへ main.py を転送して再起動します。既存ファイルの上書きに注意してください。
2. シリアル端末を閉じ、実際のポートで UID を確認します。

```powershell
python -m mtb.identify --pico COM7
Copy-Item profiles/pico.json profiles/pico.local.json
```

3. bridge.port と bridge.uid を編集します。識別結果が `target_i2c: False` なら、`roles` から `i2c_device` だけを削除します。TP04・05・07 は実行できます。
4. 最初は DUT を外し、GP19 と GP16 だけを短絡します。TP07 は送信した6バイトと受信値の一致を確認します。

```powershell
python -m pytest -v tp/test_spi.py -k tp07 --rig=profiles/pico.local.json --hardware
```

**DUT を使うときは給電を止めて短絡線を外します。** [Pico 2 と DUT の配線・C コード](pico_setup.md#dut)を確認してください。 以下の TP04～06 は [試験用コマンド A](../dut/agent.h) の実装が必要です。ファイルは `tp/test_dut.py`、`-k` で対象を選びます。[pico.json](../profiles/pico.json) の `roles` を下表と照合してください。

| TP | 必要な役割 | 接続 | 操作と確認 |
|---|---|---|---|
| TP04 | `uart` | GP0 TX → DUT RX、GP1 RX ← DUT TX、115200 8N1 | PING → PONG、BAD! → ERR、再度 PING → PONG |
| TP05 | `uart`、`pulses` | 診断 UART ＋ GP10 → タイマ入力と GP11 | 16 kHz で16パルスを与え、DUT の計数値を確認 |
| TP06 | `uart`、`i2c_device` | 診断 UART ＋ GP4 SDA、GP5 SCL、プルアップ | 0x51 の NACK 後に 0x50 のレジスタ 0x10 から 0x5A を読む |

```powershell
python -m pytest -v tp/test_dut.py -k tp04 --rig=profiles/pico.local.json --hardware
```

異常試験は [専用配線・DUT フック](faults.md) と pico_faults.json を使います。TP11 の例では同じデータを12クロックで打ち切り、診断 UART で異常を確認します。実際の TP は前後に正常通信も行います。

```python
lab.faults.spi_frame(data=bytes.fromhex("A5 5A"), clock_bits=12)
tp.expect_equal(actual=lab.uart.query("SPI?"), expected="SHORT",
                description="クロック不足の検出")
```

<a id="results"></a>

## 7　結果の確認・終了

端末に表示された実行フォルダを開きます。模擬は `artifacts/simulation/<実行ID>/`、実機は `artifacts/hardware/<実行ID>/` です。実行フォルダの中に、TP ファイル名と関数名を含むケース別フォルダができます。

| 何を確認するか | 場所 | 開くファイル |
|---|---|---|
| 合否一覧・要求対応・波形 | 実行フォルダ | `report.html` / `report.xlsx`（`--reports` 指定時） |
| 失敗した段階 | 実行フォルダ | `events.jsonl` の `phase`（準備・試験・後処理）と `result` |
| 期待値と実測値 | ケース別 | `case.json` と `checks.json`。TP が追加記録した値は `measurements.json` |
| 波形と元データ | ケース別 | PNG、CSV、`images.json`。PNG は取得値からの再描画 |
| 機器設定・ボード設定 | ケース別 | `rig.json`、`target.json` |
| 機器との通信・失敗原因 | ケース別 | `events.jsonl`、[失敗時の診断情報](automation.md#evidence) |

画像や診断ファイルは、該当する処理が実行された場合に作られます。レポートの指定を忘れた場合は[保存済みの結果から再生成](automation.md#evidence)できます。

**終了時**　pytest の最終結果を確認 → 電源出力 OFF と発生器停止を本体等で確認 → 給電を止めて配線変更。画像の保存成功と目視判定は区別します。

### 困ったとき

| 症状 | 切り分け |
|---|---|
| Replace example identifiers | local.json の YOUR_ が残っていないか、--rig のパスを確認 |
| Role ... is missing | 選択した TP に必要な roles を確認。TP01 は awg と scope、TP02 は awg と logic |
| AD3 が開けない | WaveForms GUI を閉じ、完全なシリアル番号と DWF の導入を確認 |
| DHO did not start running | 取得前に RUN へ移らない。本体の操作画面と USB 接続を確認。前回の波形を誤って読まないための確認 |
| DHO trigger timeout | CH 表示、信号源、トリガレベルと極性を確認。待ち時間は約5秒 |
| Unexpected VISA device | resource と *IDN? の型番・シリアルを照合。別の機器なら出力しない |
| Logic 8 が見つからない | Logic 2 の起動、API 有効化、TCP ポート（既定10430）、device_id を確認 |
| 周期不足・パルス数不足 | 先に波形を確認。取得窓、レート、信号線、GP11 の帰還、アイドルレベルを順に確認 |
| Pico UID mismatch | COM 番号と個体を再確認。端末の占有を解除し main.py を確認 |
| DP832 が停止しない | 本体で直ちに OFF。自動再試行せず、負荷を外した状態で設定と通信を点検 |

[共通 API](../mtb/api.py) ／ [TP 作成と判定方法](tp_authoring.md) ／ [機器ドライバの追加](instruments.md)
