# Solo 図面

回路図の端子は信号の流れに合わせて並べている。コネクタの物理配置は PCB を参照する。

| 図面 | 共通基板 | 手配線基板 |
|---|---|---|
| [回路図](MTB_Solo_Schematics.pdf) | 1 ページ（A3）。Pico 2、測定器、ジャンパ、5 V | 2 ページ（A4）。基板間・手配線端子 |
| [PCB](MTB_Solo_PCB.pdf) | 1～5 ページ | 6～10 ページ |

PCB は各基板とも表面シルクとパッド、L1、L2、L3、L4 の順。内層は GND を再充填。原寸図ではない。製造には [Gerber と実装データ](../jlcpcb/README.md) を使用する。

## 再出力

KiCad CLI 10 と PyMuPDF 1.26 系が必要。リポジトリのルートで以下を実行する。

```sh
python hardware/solo/pdf/export.py
```

回路図は KiCad の図枠を含む全ページをそのまま結合する。記号の位置を変更しても切り出し座標の更新は不要。

## 回路図の読み方

- [作図規約](https://github.com/pekopekojun/pcb/blob/master/v10/param_writer_lite/.claude/design-rules/schematic-rules.md) を参照。直結は実線で、JP-M の選択先は同名の信号で追う。線上のグローバルラベルは既存 PCB のネット名を維持するために配置。単独のものは接続先の省略を意味しない。
- 赤い×印は未実装の R23、R24、C1～C3。F1 も定格確定まで未実装。JP5 は初期開放。
- MPN と Supplier の TBD は未選定。手実装品は購入前に寸法と向きを照合する。実装区分は Assembly を参照。
- 外部端子用の追加 ESD 保護は未搭載。USB は Pico 2 モジュール上にあり、本基板には USB データ線を引き出さない。
