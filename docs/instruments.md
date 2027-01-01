# TP 別の配線とドライバ追加

[測定器操作説明書](Instrument_Manual.md)の実機チェックを済ませ、[設定例](../profiles/)を *.local.json にコピーします。実機は配線ごとに1ファイルずつ、--hardware と --rig を指定します。必要な信号名は --dut で指定します。

[接続治具の使い方](../hardware/README.md) ／ [AD3 の配線・ジャンパ設定](../hardware/ad3.md) ／ [手配線用の印刷カード](../hardware/wiring.html)（HTML を保存して開く）

## 配線早見表

表の機器設定は [profiles/](../profiles/)、ボード設定は [targets/](../targets/) にあります。[設定方法](rig.md)を確認し、給電を止めてから配線を変更します。

### 測定器・治具だけで実行（DUT を外す）

| TP | 機器設定 | 配線・確認内容 |
|---|---|---|
| [01・03](Instrument_Manual.md#ad3) | `ad3.json` | W1 → 1+、1− → GND。[BNC 装着時](../hardware/ad3.md)は W1 と CH1 を同軸で直結。TP01 は 16 kHz、Duty 25%、TP03 は直流 1.65 V。[TP01 は DHO でも測定可能](Instrument_Manual.md#dho) |
| [02](../tp/test_signals.py) | `ad3.json` / [logic8_ad3.json](logic8.md) | W1 → AD3 DIO0 または Logic 8 D0。10 kHz のクロック |
| [07](../tp/test_spi.py) | `ad3.json` / `pico.json` | MOSI と MISO だけを短絡。AD3 は JP-M 全開放で DIO4 → DIO5、Pico 2 は GP19 → GP16。Mode 0、500 kHz 要求、MSB first |
| [08](../tp/test_power.py) | [power.json](Instrument_Manual.md#power) / [dp100.json](Instrument_Manual.md#dp100) | 無負荷、出力 OFF で開始。3.3 V、100 mA 制限を設定し電源自身の電圧を確認。DP100 は専用プリセットを選択 |
| [17](pico_io.md#tp17) | `pico.json` | GP20 → GP21 と GP26 に分岐。`--dut targets/pico_io.json` |
| [18](automation.md#matrix) | `pico.json` | GP20 → GP21。`--dut targets/pico_io.json` |
| [19・20](../tp/test_loopback.py) | `pico.json` | DUT を外し、GP0 → GP1、GP10 → GP11 を接続。[ループバック手順](pico_setup.md#bench) |

TP17・18 では `--dut` を Pico 2 の信号名と GP 番号の対応付けに使います。

### MCU ボードを接続して実行

**単体確認の短絡線を外します。** 診断 UART は [DUT コマンド A](dut_setup.md#code) を 115200、8N1、ASCII、LF 終端で送受信します。Pico 2 は GP0 TX → DUT RX、GP1 RX ← DUT TX です。

| TP | 機器設定 | 配線・確認内容 |
|---|---|---|
| [04](../tp/test_dut.py) | `pico.json` / `ad3.json` | 診断 UART のみ。AD3 の場合は DIO6 TX → DUT RX、DIO7 RX ← DUT TX。送信側は1台だけ |
| [05](../tp/test_dut.py) | `pico.json` | 診断 UART ＋ GP10 → DUT タイマ入力。DUT 側で GP11 に分岐 |
| [06](../tp/test_dut.py) | `pico.json` | 診断 UART ＋ GP4 SDA、GP5 SCL、プルアップ。DUT がマスター。Pico 2 が 0x50 に応答。0x51 は空ける |
| [09](../tp/test_timer.py) | `ad3_pico.json` / [logic8_pico.json](logic8.md) | TP05 の配線から AD3 DIO1 または Logic 8 D1 にも分岐。アイドル Low を確保し、16 パルスの実測と MCU の計数を照合 |
| [10～14](faults.md) | `pico.json` | 診断 UART ＋ 試験対象のバス。TP10 は別の UART RX が必要。TP11・12 は [Solo 2セットで分担](../profiles/pico_dual_spi.json)も可 |
| [15](debug.md) | `cmsisdap.json` / `jlink.json` | SWD で CPUID を読み出す。診断 UART 不要 |
| [16](timing.md#pwm) | `ad3_pwm.json` / `logic8_pwm.json` | 上側 PWM → D2、下側 → D3。`--dut targets/pwm.json` |

Pico 2 を1台で使う TP の機器設定は、すべて `pico.json` です。MicroPython が `machine.I2CTarget` に対応していない場合、TP06・13・14 は ERROR になります。

<a id="drivers"></a>

## ドライバの追加

[mtb/api.py](../mtb/api.py) の Protocol が役割の契約です。例として既存 SDK をオシロにする場合、次のように新しい Python モジュールで接続と解放を実装します。vendor_sdk は実際の SDK に置き換えます。

```python
from contextlib import contextmanager
from mtb import Wave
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

[tp/conftest.py](../tp/conftest.py) の drivers fixture に登録し、設定の driver を vendor にします。TP01 のソースは共通のまま使えます。

```python
import pytest
from mtb import DRIVERS, Driver
from mtb.vendor import open_vendor

@pytest.fixture
def drivers():
    return {**DRIVERS, "vendor": Driver(open_vendor)}
```

新しい役割なら @runtime_checkable を付けた Protocol を定義し、contracts fixture で ROLES に追加します。TP からは lab.role("dmm").measure_voltage_v() のように使用します。プロファイルから任意の Python コードはロードしません。拡張時には [ホスト試験](../checks/test_instruments.py) の差し替え例に沿って、誤接続、タイムアウト、例外時の停止を確認します。

## 参照資料

[Digilent WaveForms SDK](https://digilent.com/blog/using-the-waveforms-sdk-with-python/) ／ [pydwf](https://pypi.org/project/pydwf/1.1.19/) ／ [DHO800/900 Programming Guide](https://download.rigol.com/en/Manual/Digital%20Oscilloscope/DHO800/DHO800900_ProgrammingGuide_EN.pdf) ／ [DP800 Programming Guide](https://download.rigol.com/en/Manual/DC%20Power%26Loads/DP800/DP800_ProgrammingGuide_EN.pdf)
