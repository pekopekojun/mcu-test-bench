# TP 別の配線とドライバ追加

[測定器操作説明書](Instrument_Manual.md)の実機チェックを済ませ、[設定例](../profiles/)を *.local.json にコピーする。実機は配線ごとに1ファイルずつ、--hardware と --rig を指定。必要な信号名は --dut で指定する。

## 配線早見表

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
| [16](automation.md) | ad3_pwm.json / logic8_pwm.json | 相補出力 → D2、D3。--dut targets/pwm.json。 |
| [17](pico_io.md) | pico_io.json | DUT を外し GP20 → GP21、GP26。--dut targets/pico_io.json。 |
| [18](advanced.md) | pico_io.json | DUT を外し GP20 → GP21。--dut targets/pico_io.json。 |

TP02・09・16 の [Logic 8 設定](logic8.md)。AD3 と DHO を組み合わせる場合は [TP01 の手順](Instrument_Manual.md#dho) を参照。

<a id="drivers"></a>

## ドライバの追加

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
import pytest
from hil import DRIVERS, Driver
from hil.vendor import open_vendor

@pytest.fixture
def drivers():
    return {**DRIVERS, "vendor": Driver(open_vendor)}
```

新しい役割なら @runtime_checkable を付けた Protocol を定義し、contracts fixture で ROLES に追加する。TP からは lab.role("dmm").measure_voltage_v() のように使用する。プロファイルから任意の Python コードはロードしない。拡張時には [ホスト試験](../checks/test_instruments.py) の差し替え例に沿って、誤接続、タイムアウト、例外時の停止を確認する。

## 参照資料

[Digilent WaveForms SDK](https://digilent.com/blog/using-the-waveforms-sdk-with-python/) ／ [pydwf](https://pypi.org/project/pydwf/1.1.19/) ／ [DHO800/900 Programming Guide](https://download.rigol.com/en/Manual/Digital%20Oscilloscope/DHO800/DHO800900_ProgrammingGuide_EN.pdf) ／ [DP800 Programming Guide](https://download.rigol.com/en/Manual/DC%20Power%26Loads/DP800/DP800_ProgrammingGuide_EN.pdf)
