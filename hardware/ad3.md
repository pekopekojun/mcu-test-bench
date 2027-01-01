# Analog Discovery 3 の接続案

[共通基板](README.md)の右端 J5 に AD3 をつなぎます。PC と AD3 は USB で接続します。右側の測定器端子は手配線基板上にあります。下駄基板に交換すると J6 から専用配線に接続されます。3.3 V ロジック、非絶縁、共通 GND が前提です。

## BNC 拡張ボードを使う場合

Digilent Discovery BNC Adapter を AD3 本体に直接装着します。共通基板への機械的な直挿しは想定しません。PC との USB 接続と Python のプロファイルは共通です。

| 信号 | BNC 装着時の接続 |
|---|---|
| CH1・CH2 | BNC プローブで DUT へ。外皮は共通 GND。差動入力のマイナス側は接地されるため、浮いた2点間には使わない |
| W1・W2 | BNC 出力から対象へ直接接続。J5 の9・10番はハーネスで未結線とし、パネルの W1・W2 には出力されない |
| DIO0～15・GND | 外周の 2×15 ヘッダから J5 へ。下表の J5 5・6・11・12 番に GND、15～30 番に対応する DIO のみを結線 |

**BNC 用ハーネスは20線**です。ヘッダの向きと信号名を実物で照合し、通常用と区別します。オシロだけなら J5 は不要です。接続先が共通 GND に接続可能なことを確認します。

| TP | BNC 用配線（DUT なし、JP-M・JP-L 開放） |
|---|---|
| 01・03 | W1 → CH1 を BNC 同軸で直結。CH1 は DC 結合、W1 は 0 Ω 設定。パネル配線なし |
| 02 | BNC 変換リードで W1 中心 → パネル DIO0、外皮 → G9。DIO0 は入力。デジタル用ハーネスも接続 |
| 04・07・09・16 | デジタル用ハーネスを接続し、下表の DIO と JP-M を使用 |

[配線カード](wiring.html) の TP01～03 では「BNC」を選択します。実機とハーネスでの動作は未確認です。

根拠：[AD3 データシート BNC Adapter・Connector Type](https://files.digilent.com/datasheets/Analog-Discovery-3-Datasheet.pdf) ／ [Discovery BNC Reference Manual](https://digilent.com/reference/_media/analog_discovery_bnc_adapter_board%3Adiscoverybnc_rm.pdf)

## 通常ハーネスでの試験ごとの配線

**配線変更は全機器の電源を切ってから行います。** JP-M は3か所ともジャンパを外して開始し、観測する列だけ中央と奥（AD3）をつなぎます。Logic 8 は中央と手前（J4A）、GPIO は中央と右（Pico 2）です。各信号の接続先は1つだけです。

| TP | JP-M | 手配線 | 機器設定 |
|---|---|---|---|
| 01・03 波形測定 | 全開放 | AD3 の別出しリードで CH1+ → W1、CH1− → G8。DUT なし | [ad3.json](../profiles/ad3.json) |
| 02 クロック | 全開放 | W1 → DIO0。DUT なし | ad3.json |
| 04 診断 UART | 全開放 | DIO6 → DUT RX、DIO7 ← DUT TX、G9 → DUT GND。U1・U2 は外す | ad3.json |
| 07 SPI 折り返し | 全開放 | DIO4 → DIO5 だけを短絡。DUT なし | ad3.json |
| 09 タイマ実測 | T3 のみ AD3 | [Pico 2 と DUT の配線](README.md)に加え、DUT タイマ入力から T3 に分岐 | [ad3_pico.json](../profiles/ad3_pico.json) |
| 16 相補 PWM | P1・P2 のみ AD3 | 上側ロジック出力 → P1、下側 → P2、DUT GND → G4。電力段は外す | [ad3_pwm.json](../profiles/ad3_pwm.json) |

**SPI では DIO2 が CS、DIO3 が SCK の出力になります。** JP-M を外しても右側の DIO 端子は AD3 に直結しています。DIO2・DIO3 の手配線も外してください。観測時は入力に設定し、同じ DIO に別の信号を配線しません。ジャンパ設定はソフトで検出できません。

| JP-M | 中央の J1 | Pico 2（右） | 奥の AD3 | 手前の Logic 8 |
|---|---|---|---|---|
| T3 | 9 | GP9 | DIO1 | J4A-5 / D1 |
| P1 | 21 | GP2 | DIO2 | J4A-3 / D2 |
| P2 | 23 | GP3 | DIO3 | J4A-1 / D3 |

右側の手配線用ピンヘッダも **2.54 mm ピッチ**です。波形出力（JW）は左から G8（シルクは G）・W1・W2 です。デジタルは左列が DIO0～7、右列が DIO8～15 で、DIO0 の上に G9 を置きます。

## J5 通常ハーネス

**AD3 側で CH1±・CH2± の4本を分岐して測定点に直結します。J5 の1～4番には圧着端子を入れず、基板上も未接続とします。**

J5 は極性付き 2×15 極です。表の番号は**共通基板側**で、基板表面を上、USB を奥にして右奥の「1」が1番です。右列が奇数、左列が偶数です。AD3 側は [Digilent 公式ピン図（3ページ）](https://files.digilent.com/datasheets/Analog-Discovery-3-Datasheet.pdf)の信号名で対応させます。ストレート結線を仮定せず、ケーブル単体で向きと全極の導通・短絡を確認します。

| J5 奇数 | AD3 信号 | J5 偶数 | AD3 信号 |
|---|---|---|---|
| 1 | 未接続 | 2 | 未接続 |
| 3 | 未接続 | 4 | 未接続 |
| 5 | GND | 6 | GND |
| 7 | V+（未接続） | 8 | V−（未接続） |
| 9 | W1 | 10 | W2 |
| 11 | GND | 12 | GND |
| 13 | T1（未接続） | 14 | T2（未接続） |
| 15・17・19・21 | DIO0～3 | 16・18・20・22 | DIO8～11 |
| 23・25・27・29 | DIO4～7 | 24・26・28・30 | DIO12～15 |

- **CH1−・CH2− は差動入力**です。基板上で GND に固定しません。DUT の単端測定では、例えば CH1+ を測定点、CH1− をその近くの DUT GND に接続し、DUT と治具の共通 GND も確保します。
- J5 の GND 4本は全て共通 GND へです。電源とトリガの4極は配線しません。AD3 のトリガ T1・T2 とパネルのタイマ T1・T2 は別信号です。
- W1・W2 と DIO0～15 は [交換基板の J6](README.md) につながります。手配線時は右側の端子を使い、下駄基板で結線した信号には追加配線しません。

## GND の本数を決めた理由

| 製品 | コネクタの GND 配置 |
|---|---|
| [Saleae Logic 8](https://new.saleae.com/support/specifications-hardware/electrical-characteristics/are-the-ground-pins-required-for-each-input-used) | 各信号に1本。内部で共通。高速信号などで必要に応じて追加接続 |
| [Digilent AD3](https://files.digilent.com/datasheets/Analog-Discovery-3-Datasheet.pdf) | 30極中4本 |
| [Total Phase Aardvark I²C/SPI](https://www.totalphase.com/media/support/article_attachments/200626813/aardvark-v5.15.pdf) | 10極中2本（2・10番） |

手配線側は探しやすさを優先し、各区画に1個ずつ配置します。基板間は J1 に16本、J6 に14本の GND を分散します。必要な GND 線の本数は立ち上がり時間や配線長にもよるため、試作時に DUT 端で確認します。
