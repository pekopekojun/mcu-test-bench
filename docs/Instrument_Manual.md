# 測定器操作説明書｜Cortex-M HIL

**対象**　Windows／PowerShell、Python 3.12。既存のテストプログラム（TP）から測定器を操作する手順です。実機動作は未確認です。

| やりたいこと | 必要な機器 | 操作例 |
|---|---|---|
| 初めて波形を測る | Analog Discovery 3（AD3）1台 | [矩形波・直流・クロック](#ad3) |
| オシロを外付けに替える | AD3 ＋ RIGOL DHO800/900 系 | [単発取得](#dho) |
| デジタル信号を測る | Saleae Logic 8 ＋ AD3 または Pico | [ロジアナ](#logic8) |
| 電圧を設定して読み戻す | RIGOL DP832 / DP832A | [電源単体](#power) |
| 通信・パルスを試す | Pico / Pico 2、必要に応じて DUT | [通信・異常注入](#pico) |
| 波形・実測値を確認する | PC | [結果とトラブル対処](#results) |

**初回の推奨順**　PC 模擬 → AD3 単体の TP01 → 保存画像を確認 → 必要な機器を追加。

## 1　PC の準備

リポジトリ直下で実行します。以下の `$py` は仮想環境内の Python です。PowerShell を開き直したら代入行を再実行します。

```powershell
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py -m pytest -v tp/test_signals.py -k tp01
```

**確認**　1件が PASSED、出力先が artifacts/simulation/。この段階では機器を接続しません。以降の --hardware 付きコマンドは実際に機器を操作します。

### 実機を使う前のチェック

- [ ] モータ、インバータ、負荷を外す。本書では信号 GND を共有できる 3.3 V ロジック回路に限定する。
- [ ] 配線変更前に出力を OFF にし、給電を止める。出力同士を接続しない。片側だけ無給電の状態で信号を印加しない。
- [ ] 接地型オシロのグランドリードは接地できる基準点にだけ接続する。電力段や浮いた電位には接続しない。[DHO800 取扱説明書](https://au.rigol.com/Images/DHO800_UserGuide_EN_tcm7-5920.pdf#page=15)
- [ ] 使うチャネル、入出力方向、定格、電圧・電流上限、手動停止方法を確認する。同じ機器を他のソフトや別の試験から操作しない。

### 接続設定の作り方

1. 各節の Copy-Item は初回のみ実行します。既に設定済みの local.json は上書きしないでください。
2. コピーしたファイルをテキストエディタで開き、YOUR_ で始まる値、サンプルの COM 番号や IP アドレスを実機に置き換えます。JSON にコメントは書けません。
3. devices は機器の一覧、roles は用途の割当です。**devices に書いた機器は全台接続**されます。役割を外した機器は devices からも削除します。
4. --rig には編集した local.json を指定します。--hardware と併用し、実機では一度に1ファイルだけ選びます。-k は TP 番号による絞り込みです。

<a id="ad3"></a>

## 2　AD3 で波形を生成・測定する

**準備**　WaveForms と DWF ライブラリをインストールし、WaveForms で実機を認識できることを確認したら GUI を閉じます。DUT（試験対象）は外します。

```powershell
& $py -m hil.identify --ad3
Copy-Item profiles/ad3.json profiles/ad3.local.json
```

出力されたシリアル番号全体を discovery.serial に転記します。初回は channel=1、output=1、max_v=3.3、points=4096、rate_hz=2000000 を使用します。

| TP | 電源を切って接続 | 自動操作 | 合格範囲 |
|---|---|---|---|
| TP01 | W1 → 1+、1− → GND | 0～3.3 V の矩形波を生成・取得 | 15,840～16,160 Hz、Duty 24～26% |
| TP02 | W1 → DIO0 | 10 kHz、Duty 50% を生成・取得 | 9,900～10,100 Hz |
| TP03 | W1 → 1+、1− → GND | 1.65 V を出力し平均値を測定 | 1.60～1.70 V |

```powershell
& $py -m pytest -v tp/test_signals.py -k tp01 --rig=profiles/ad3.local.json --hardware
```

**確認**　scope_pwm.png と scope_pwm.csv を開き、クリップや欠落がなく約 62.5 µs ごとに立ち上がることを確認します。TP02、TP03 は配線に合わせて -k の番号を変更します。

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

VISA ランタイムを導入し、機器を USB または LAN で接続します。電源は出力 OFF を確認します。

```powershell
& $py -m hil.identify --visa
```

一覧は接続先の候補です。LAN で一覧にない場合は本体の IP と VISA 設定ツールでアドレスを確認します。機器が特定できたら VISA ツールから `*IDN?` を問い合わせ、カンマ区切りの第2項目で型番、第3項目でシリアルを確認します。resource は VISA アドレス全体、serial は第3項目です。

### AD3 ＋ DHO の2台で実行

```powershell
Copy-Item profiles/mixed.json profiles/dho.local.json
```

コピー先を次の構成にします。Pico を使わないので bridge と関連する役割を除いています。例の IP は置き換えてください。

```json
{
  "devices": {
    "discovery": {"driver": "ad3", "serial": "YOUR_AD3_SERIAL", "max_v": 3.3},
    "oscilloscope": {"driver": "rigol_dho", "resource": "TCPIP0::192.0.2.10::INSTR", "serial": "YOUR_DHO_SERIAL", "channel": 1}
  },
  "roles": {"awg": "discovery", "scope": "oscilloscope"}
}
```

1. W1 を CH1 のプローブ先端、回路の接地基準をプローブの GND に接続します。
2. DHO で CH1 表示を ON、DC 結合、プローブ倍率を実物に合わせます。0～3.3 V が収まり、横方向に 5～10 周期見えるようにします。
3. トリガ源 CH1、立上り、約 1.65 V に設定します。これらは本体で設定する項目です。
4. 次のコマンドで単発取得します。

```powershell
& $py -m pytest -v tp/test_signals.py -k tp01 --rig=profiles/dho.local.json --hardware
```

**確認**　終了時は DHO が STOP。通常表示メモリの波形が scope_pwm.png に保存されます。連続表示に戻すときは本体で RUN にします。一定電圧でエッジがない TP03 には AD3 を使います。

<a id="logic8"></a>

## 4　Saleae Logic 8 で測る

Logic 2 を同じ PC で起動し、Automation API サーバーを有効にします。Logic 2 は起動したまま、手動取得は停止します。

```powershell
& $py -m pip install -r requirements-logic8.txt
& $py -m hil.identify --logic8
Copy-Item profiles/logic8_ad3.json profiles/logic8_ad3.local.json
```

analyzer.device_id と discovery.serial を入力します。TP02 では AD3 W1 を **Logic 8 の D0** に接続し、GND を共通にします。

```powershell
& $py -m pytest -v tp/test_signals.py -k tp02 --rig=profiles/logic8_ad3.local.json --hardware
```

**確認**　logic_clock.png の周期が約 100 µs。D0～D7 のうち1本を選択します。設定例は 50 MS/s、100,000点、2 ms です。

```python
with lab.awg.square(frequency_hz=10_000, duty_percent=50, low_v=0, high_v=3.3):
    trace = lab.logic.capture_bit(line=0)
trace.save(evidence_dir, "logic_clock", caption="D0のクロック")
frequency_hz = trace.pwm(threshold=0.5).frequency_hz
```

**Pico と組み合わせる場合**　[TP09 の設定例](logic8.md) に従い、GP10 を DUT タイマ入力、GP11、Logic 8 D1 に分岐します。診断 UART も必要です。アイドル Low から取得を開始し、立上りが16回、MCU の計数も16、周波数が 15,840～16,160 Hz であることを確認します。

<a id="power"></a>

## 5　DP832 / DP832A の出力を確認する

**無負荷の単体試験です。DUT は接続しません。** 専用 CH1 の出力を OFF にし、トラッキングとタイマを無効にします。第3節の VISA 確認を行います。

```powershell
Copy-Item profiles/power.json profiles/power.local.json
```

supply.resource と supply.serial を入力します。channel=1、max_v=3.3、max_a=0.1 を確認します。設定ファイルは上限、TP が実際の指令値です。

```powershell
& $py -m pytest -v tp/test_power.py -k tp08 --rig=profiles/power.local.json --hardware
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

<a id="pico"></a>

## 6　Pico で通信とパルスを操作する

1. [Pico の初期設定](pico_setup.md#pico-setup) に従い、専用ボードへ main.py を転送して再起動します。既存ファイルの上書きに注意してください。
2. シリアル端末を閉じ、実際のポートで UID を確認します。

```powershell
& $py -m hil.identify --pico COM7
Copy-Item profiles/pico.json profiles/pico.local.json
```

3. bridge.port と bridge.uid を編集します。I2CTarget 非対応の環境で SPI だけを試す場合、roles は `{"spi":"bridge"}` のみにします。
4. 最初は DUT を外し、GP19 と GP16 だけを短絡します。TP07 は送信した6バイトと受信値の一致を確認します。

```powershell
& $py -m pytest -v tp/test_spi.py -k tp07 --rig=profiles/pico.local.json --hardware
```

**DUT を使うときは短絡線を外します。** 以下の TP04～06 は [試験用コマンド A](../dut/agent.h) の実装が必要です。ファイルは tp/test_dut.py、-k で対象を選びます。

| TP | 接続 | 操作と確認 |
|---|---|---|
| TP04 | GP0 TX → DUT RX、GP1 RX ← DUT TX、115200 8N1 | PING → PONG、BAD! → ERR、再度 PING → PONG |
| TP05 | 上記 ＋ GP10 → タイマ入力と GP11 | 16 kHz で16パルスを与え、DUT の計数値を確認 |
| TP06 | 診断 UART ＋ GP4 SDA、GP5 SCL、プルアップ | 0x51 の NACK 後に 0x50 のレジスタ 0x10 から 0x5A を読む |

```powershell
& $py -m pytest -v tp/test_dut.py -k tp04 --rig=profiles/pico.local.json --hardware
```

異常試験は [専用配線・DUT フック](faults.md) と pico_faults.json を使います。TP11 の例では同じデータを12クロックで打ち切り、診断 UART で異常を確認します。実際の TP は前後に正常通信も行います。

```python
lab.faults.spi_frame(data=bytes.fromhex("A5 5A"), clock_bits=12)
tp.expect_equal(actual=lab.uart.query("SPI?"), expected="SHORT",
                description="クロック不足の検出")
```

<a id="results"></a>

## 7　結果の確認・終了

端末の最終行付近の TP 出力先を開きます。実機は artifacts/hardware/、模擬は artifacts/simulation/ の配下です。今回の実行 ID と TP 名を確認してください。

| 確認事項 | 開くファイル |
|---|---|
| 期待値、実測値、単位、個別の合否 | checks.json |
| 実際に使用した機器と設定 | rig.json、ケース別 events.jsonl |
| 入出力の時系列、失敗した段階 | ケース別および実行全体の events.jsonl |
| 波形と元データ | PNG、CSV、images.json。PNG は取得値からの再描画 |
| TP が明示的に記録した数値 | measurements.json |

**終了時**　pytest の最終結果を確認 → 電源出力 OFF と発生器停止を本体等で確認 → 給電を止めて配線変更。画像の保存成功と目視判定は区別します。

### 困ったとき

| 症状 | 切り分け |
|---|---|
| Replace example identifiers | local.json の YOUR_ が残っていないか、--rig のパスを確認 |
| Role ... is missing | 選択した TP に必要な roles を確認。TP01 は awg と scope、TP02 は awg と logic |
| AD3 が開けない | WaveForms GUI を閉じ、完全なシリアル番号と DWF の導入を確認 |
| DHO trigger timeout | CH 表示、信号源、トリガレベルと極性を確認。待ち時間は約5秒 |
| Unexpected VISA device | resource と *IDN? の型番・シリアルを照合。別の機器なら出力しない |
| Logic 8 が見つからない | Logic 2 の起動、API 有効化、TCP ポート（既定10430）、device_id を確認 |
| 周期不足・パルス数不足 | 先に波形を確認。取得窓、レート、信号線、GP11 の帰還、アイドルレベルを順に確認 |
| Pico UID mismatch | COM 番号と個体を再確認。端末の占有を解除し main.py を確認 |
| DP832 が停止しない | 本体で直ちに OFF。自動再試行せず、負荷を外した状態で設定と通信を点検 |

[共通 API](../hil/api.py) ／ [TP 作成と判定方法](tp_authoring.md) ／ [機器ドライバの追加](instruments.md)
