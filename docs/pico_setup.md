# Pico 2 の初期設定と単体確認

Pico 2 に試験用プログラムを入れ、**DUT（試験対象のマイコン基板）をつなぐ前に**、Pico 2 だけで動作を確かめるまでの手順です。[PC の準備](../README.md#start)を済ませてから始めます。

| この資料の後に読むもの | 内容 |
|---|---|
| [DUT の接続と診断コマンド](dut_setup.md) | マイコン基板との配線、DUT 側に入れる C コード |
| [通信異常試験](faults.md) ／ [GPIO・ADC・PWM](pico_io.md) ／ [仮想周辺](advanced.md#virtual) | 目的別の使い方 |
| [停止時の動作・版管理・更新](pico_maintenance.md) | 通信が切れたときの出力、FW の版、`main.py` の更新手順 |

## 用意するもの

| 項目 | 条件 |
|---|---|
| Pico 2 | 無印（Wi-Fi なし）。試験専用にします。**A4 版のチップを推奨**します（[理由](#e9)） |
| MicroPython | [公式の Arm 版](https://micropython.org/download/RPI_PICO2/)。v1.27.0 を基準とします |
| ジャンパ線 | 単体確認用に3本 |
| 接続しないもの | DUT、モータなどの負荷、電力段。扱える信号は 3.3 V 系だけです |

<a id="pico-setup"></a>

## 1. 試験用プログラムを入れる

1. MicroPython が未導入なら、BOOTSEL を押しながら USB 接続します。表示されたドライブに UF2 ファイルをコピーし、再起動を待ちます。
2. シリアル端末を閉じ、次のコマンドで COM 番号を確認します。

```powershell
python -m pip install mpremote
python -m serial.tools.list_ports -v
```

3. 以下の `COM7` を実際の番号に変えて、ボードの種類を確認します。`RPI_PICO2` と PIO・DMA が表示されれば次へ進みます。

```powershell
python -m mpremote connect COM7 exec "import sys,rp2; print(sys.implementation._build, rp2.PIO(2), rp2.DMA)"
```

4. [main.py](../pico/main.py) を転送します。**Pico 2 内の同名ファイルは上書きされます。**

```powershell
python -m mpremote connect COM7 fs cp pico/main.py :main.py
```

5. USB を抜いて挿し直すと、`main.py` が起動します。次のコマンドで応答を確認します。

```powershell
python -m mtb.identify --pico COM7
```

| 表示項目 | 正しい値 | 違うとき・次にすること |
|---|---|---|
| `api` / `build` | `2` / `RPI_PICO2` | Pico 2 無印か、Arm 版 MicroPython かを確認します |
| `fw` | PC 側の版と同じ | `main.py` を転送し直します |
| `uid` | Pico 2 ごとの固有番号 | 次の手順で設定ファイルに書きます |
| `target_i2c` | I²C 試験には `True` が必要 | `False` なら設定の `roles` から `i2c_device` を削除し、I²C 試験を除外します |

<a id="bench"></a>

## 2. Pico 2 だけで確認する

1. 設定ファイルをコピーします。コピーは初回だけです。

```powershell
Copy-Item profiles/pico.json profiles/pico.local.json
```

2. `profiles/pico.local.json` の `port` に COM 番号、`uid` に手順1で表示された値を書きます。単体確認では `roles` から `i2c_device` を外します。
3. **USB を抜いてから**、次の3組を接続します。括弧内は物理ピン番号です。

| 機能 | 接続 | 確認する TP |
|---|---|---|
| SPI | GP19 (25) と GP16 (21) | TP07 |
| UART | GP0 (1) と GP1 (2) | TP19 |
| パルス | GP10 (14) と GP11 (15) | TP20 |

4. USB を接続し、1行ずつ実行します。実機では、配線の取り違えを防ぐため1回に1ファイルだけ実行します。

```powershell
python -m pytest -q tp/test_spi.py --rig=profiles/pico.local.json --hardware --reports
python -m pytest -q tp/test_loopback.py --rig=profiles/pico.local.json --hardware --reports
```

**成功の目安**　1行目で `1 passed`、2行目で `4 passed` と表示されます。失敗したときは[困ったとき](troubleshooting.md#pico)を参照してください。

SPI の条件は、モード0、500 kHz 要求、8 bit、MSB first です。GP17 が CS、GP18 が SCK です。GPIO と ADC を確かめるときは、[TP17](pico_io.md)（GP20 を GP21 と GP26 に分岐）へ進みます。

## 3. DUT につなぐ

USB を抜き、**3組のジャンパをすべて外します。** その後、[DUT の接続と診断コマンド](dut_setup.md)へ進みます。

<a id="e9"></a>

## Pico 2 のチップ版（RP2350 のエラッタ E9）

初期版 A2 のチップでは、入力端子の電圧が Low と High の中間にあると、最大約 120 µA の漏れ電流が流れます。弱いプルダウンでは約 2 V で止まり、Low にならないことがあります。**A4 版で修正済みです。** 版はチップ上面の刻印で確認できます。[Raspberry Pi の説明](https://www.raspberrypi.com/news/rp2350-a4/)

| A2 を使う場合 | 対処 |
|---|---|
| アイドル Low を外付け抵抗で保つ線（GP11 の帰還、DUT のタイマ入力など） | 8.2 kΩ 以下でプルダウンします。Pico の内蔵プルダウンに頼りません |
| 試験終了後や `hiz` で入力に戻した線 | DUT 側のプルダウンも 8.2 kΩ 以下か確認し、実際の電圧を測ります |
| 未接続の入力 | 読み値を「断線なし」の根拠にしません |

## 参照資料

[Pico 2 ピン図](https://pip-assets.raspberrypi.com/categories/1005-raspberry-pi-pico-2/documents/RP-008301-DS-1-Pico-2-Pinout.pdf) ／ [MicroPython RP2](https://docs.micropython.org/en/v1.27.0/rp2/quickref.html) ／ [I2CTarget](https://docs.micropython.org/en/v1.27.0/library/machine.I2CTarget.html) ／ [StateMachine](https://docs.micropython.org/en/v1.27.0/library/rp2.StateMachine.html)
