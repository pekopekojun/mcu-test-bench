# 共通測定器 API と実機試験

TP は [tp/](../tp/) に置く。ファイル単位で配線を固定し、関数名と @tp.case の description で対象と期待動作を示す。テスト本体には単位付きの刺激、取得処理、期待値、許容差を残す。USB のポートや SCPI コマンドはドライバだけが扱う。

## 1. PC だけで実行する

リポジトリ直下で仮想環境を有効にし、以下を実行する。CI は Python 3.12。模擬実行には WaveForms や VISA ランタイムは不要。

```sh
python -m pip install -r requirements.txt
python -m pytest -v tp --junitxml=artifacts/tp.xml
python -m pytest -v tp/test_timer.py
```

既定は [sim.json](../profiles/sim.json)。理想的なループバックと模擬 MCU を使い、出力は発生しない。実機でも同じ TP を使う。配線の異なる複数ファイルをまとめた実機実行は拒否する。既存の tests/ と --bench は別の起動方法で、従来どおり利用できる。

## 2. 機器と接続を設定する

TP02・TP09 のロジアナは [Saleae Logic 8](logic8.md) に切り替え可能。下表は AD3 を使用する場合の配線。

1. AD3 は Digilent WaveForms と DWF ライブラリをインストールし、動作を確認後に GUI を閉じる。Python は pydwf 1.1.19 を使用。RIGOL は PC に VISA 実装を導入する。PyVISA-py の場合は接続に必要な依存パッケージを導入し、機器設定に `"backend": "@py"` を追加する。
2. Pico は [従来のファームと配線](pico_setup.md#pico-setup) を共用する。専用の Pico ポートだけに hello を送る。UART ターミナルを閉じる。
3. 下のコマンドで個体を確認する。AD3 は列挙された完全なシリアル番号、Pico は uid、RIGOL は USB 接続。resource は USB のまま、serial に *IDN? の第3フィールドを指定する。
4. [profiles/](../profiles/) の該当ファイルを同じ場所の *.local.json にコピーし、YOUR_ で始まる仮値、ポート等を変更する。ローカル設定は Git 管理外。実機は --hardware と明示した JSON の両方が必要。模擬ドライバとの混在は拒否する。

```powershell
python -m hil.identify --ad3
python -m hil.identify --pico COM7
python -m hil.identify --visa
Copy-Item profiles/ad3.json profiles/ad3.local.json
# AD3 の serial を編集し、TP01 の配線を確認した後に実行
python -m pytest -v tp/test_signals.py -k tp01 --rig=profiles/ad3.local.json --hardware
```

機器は 1 TP ごとに開閉する。同じ機器に複数の役割を割り当てる場合、devices に一度だけ登録し、roles から同じ名前を参照する。指定した機器は全台を開くので、使わない機器と役割は設定から取り除く。1台の治具を別プロセスから同時使用しない。

## 3. 配線と試験条件

最初は負荷、モータ、インバータを外し、3.3 V ロジックで確認する。信号 GND を共通化できる非絶縁の低電圧回路に限定し、電源は切ってから配線変更する。出力の並列接続や片側無給電時の信号印加を避ける。自動出力停止は強制終了、断線、機器の故障に対するハード保護にはならない。電源を接続する試験は専用チャネル、出力 OFF、トラッキング・タイマ機能無効、負荷なしで確認する。

| TP | テンプレート | 配線・動作 |
|---|---|---|
| [01〜03](../tp/test_signals.py) | ad3.json | W1 を 1+ と DIO0 に分岐し 1− を GND へ。DUT は外す。16 kHz・25% の矩形波、10 kHz クロック、1.65 V の順に測定。 |
| [04](../tp/test_dut.py) | ad3.json または pico.json | AD3 の DIO6 TX → DUT RX、DIO7 RX ← DUT TX。Pico は GP0 TX、GP1 RX。片方だけを使う。115200、8N1、ASCII、LF、DUT コマンド A。 |
| [05〜06](../tp/test_dut.py) | pico.json | UART に加え GP10 → DUT タイマ入力 → GP11 へ帰還。GP4 SDA / GP5 SCL に適切なプルアップ。DUT が主導し、Pico は 0x50 のレジスタ機器を模擬。0x51 に他の機器を置かない。machine.I2CTarget 非対応の場合は i2c_device を外して TP04〜05 のみ選ぶ。 |
| [07](../tp/test_spi.py) | ad3.json または pico.json | DUT を外して MOSI と MISO を短絡。AD3 は DIO4 → DIO5（CS 2、SCK 3）、Pico は GP19 → GP16（CS 17、SCK 18）。Mode 0、500 kHz 要求、MSB first。 |
| [08](../tp/test_power.py) | power.json | DP832 / DP832A 単体。3.3 V、100 mA 制限を設定し、出力して電源自身の電圧読出しを確認する。独立した電圧校正は別途行う。 |
| [08](../tp/test_power.py) | dp100.json | [ALIENTEK DP100](Instrument_Manual.md#dp100)。専用プリセットを選び、無負荷・出力 OFF で開始。 |
| [09](../tp/test_timer.py) | ad3_pico.json | Pico の UART と TP05 の配線を使用。DUT のタイマ入力から AD3 DIO1 にも分岐し、アイドル Low を確保。ロジアナの立上りトリガを準備してから Pico で 16 パルス送信。実測エッジ数と MCU のカウントを照合。 |
| [10〜14](faults.md) | pico_faults.json | DUT A の診断 UART と試験対象のバスを接続。TP07 の短絡を外す。 |
| [15](debug.md) | cmsisdap.json または jlink.json | USB / SWD、CPUID 読出し。診断 UART 不要。 |

実行例は各テンプレートを編集済みの想定。各コマンドの前に対応する配線に変更する。

```sh
python -m pytest -v tp/test_dut.py -k tp04 --rig=profiles/ad3.local.json --hardware
python -m pytest -v tp/test_dut.py --rig=profiles/pico.local.json --hardware
python -m pytest -v tp/test_timer.py --rig=profiles/ad3_pico.local.json --hardware
python -m pytest -v tp/test_power.py --rig=profiles/power.local.json --hardware
```

## 4. オシロを切り替える

[mixed.json](../profiles/mixed.json) は AD3 が波形生成とロジアナ、DHO が波形取得、Pico が通信・パルス生成を受け持つ。TP01 だけなら bridge とその4役を削除できる。W1 を DHO の CH1 に配線し、プローブ倍率・DC 結合・縦軸・時間軸・トリガを実機で設定する。16 kHz では画面内に 5〜10 周期程度を入れ、立上りトリガのレベルを 1.65 V 付近に設定する。

```sh
python -m pytest -v tp/test_signals.py -k tp01 --rig=profiles/mixed.local.json --hardware
```

- DHO は単発取得後に STOP を待ち、通常表示メモリを BYTE で取得する。終了後は停止状態。トリガ未成立でタイムアウトするので、一定 DC しかない TP03 には AD3 を使う。異なる時間軸での生波形を同一視しない。
- AD3 のチャネルと W 出力は 1 始まり、DIO は 0 始まり。rate_hz と range_v は要求値。解析は実際のサンプルレートで行う。取得は有限長で、TP09 は先頭 1/8 がトリガ前。既定は 4096 点、約 2 MS/s。ロジアナは 16 bit で取り込み指定した 1 本を返す。
- AD3 の各機能は同じハンドルを使う。UART、SPI、ロジアナは同時使用を前提にしない。TP09 は AD3 がトリガ待ちの間に別機器の Pico が動作する。USB 往復時間は判定に使わない。
- AWG と電源は with のスコープで操作する。どちらも max_v で正電圧の設定上限を指定する。DP832 は max_a も必須。出力前の設定値照合と終了時の OFF 確認を行う。出力の実電圧、オーバーシュート、回路の安全性は実機で確認する。

## 5. 証跡と読み方

artifacts/{simulation または hardware}/実行ID/ に結果 events.jsonl と TP 別フォルダを作成。各 TP に rig.json、機器の識別情報などを含む events.jsonl を保存する。波形試験では先に PNG・CSV を保存し、同じサンプルで判定する。PNG は Matplotlib で再描画した画像。横軸の原点は取得データの先頭。record を呼ぶ試験では measurements.json に観測値を残す。設定には秘密情報を含めない。

Wave.pwm はしきい値を横切る立上り間の完全な周期を使用し、平均周波数と全 High 時間の割合を返す。単位は Hz と %。周期不足や粗すぎるデータは RigError。ジッタ・単発の異常・エッジ品質を判定する際は専用の判定を追加する。許容値は TP の例であり製品仕様に合わせて変更する。

## 6. 機器の追加

[hil/api.py](../hil/api.py) の Protocol が役割の契約。例として既存 SDK をオシロにする場合、次のように新しい Python モジュールで接続と解放を実装する。vendor_sdk は実際の SDK に置き換える。

```python
from contextlib import contextmanager
from hil import Wave
import vendor_sdk

class VendorScope:
    def __init__(self, device):
        self.device = device

    def capture(self):
        volts, actual_rate_hz = self.device.read_new_trace(timeout_s=5)
        return Wave(volts, actual_rate_hz)

@contextmanager
def open_vendor(log, *, serial):
    with vendor_sdk.open(serial) as device:
        log({"serial": serial})
        yield {"scope": VendorScope(device)}
```

[tp/conftest.py](../tp/conftest.py) の drivers fixture に登録し、設定の driver を vendor にする。TP01 のソースは共通のまま使える。

```python
from hil import Driver
from hil.vendor import open_vendor

@pytest.fixture
def drivers():
    return {**DRIVERS, "vendor": Driver(open_vendor)}
```

新しい役割なら @runtime_checkable を付けた Protocol を定義し、contracts fixture で ROLES に追加する。TP からは lab.role("dmm").measure_voltage_v() のように使用する。プロファイルから任意の Python コードはロードしない。拡張時には [ホスト試験](../checks/test_instruments.py) の差し替え例に沿って、誤接続、タイムアウト、例外時の停止を確認する。

## 参照資料

[Digilent WaveForms SDK](https://digilent.com/blog/using-the-waveforms-sdk-with-python/) ／ [pydwf](https://pypi.org/project/pydwf/1.1.19/) ／ [DHO800/900 Programming Guide](https://download.rigol.com/en/Manual/Digital%20Oscilloscope/DHO800/DHO800900_ProgrammingGuide_EN.pdf) ／ [DP800 Programming Guide](https://download.rigol.com/en/Manual/DC%20Power%26Loads/DP800/DP800_ProgrammingGuide_EN.pdf)
