# AI エージェント向けの入口

Cortex-M0～M33 の実機統合テスト環境です。Python 3.12 / pytest、パッケージ名は `mtb`。ここには共通の約束だけを書きます。作業に合う資料を読んでから始めてください。

| 作業 | 最初に読む資料 |
|---|---|
| テストプログラム（TP）を追加・変更する | **[AI 向け指示書](docs/AI_TP_Guide.md)（必読）** |
| 仕様の書き方・結果の見方 | [TP の作成と試験仕様 JSON](docs/tp_authoring.md) |
| 測定器ドライバを追加する | [ドライバの追加](docs/instruments.md#drivers) |
| 配線を扱う ／ 基板を設計する | [治具の使い方](hardware/README.md) ／ [治具の設計](hardware/design.md) |
| DUT 側の処理を書く | [DUT の接続と診断コマンド](docs/dut_setup.md) |
| `mtb/gui.py` の画面を変更する | [画像の更新](docs/gui.md#capture) |
| `pico/main.py` を変更する | [版管理と更新手順](docs/pico_maintenance.md#update) |
| どこまで実機で確認済みか | [確認状況](docs/status.md) |
| 残っている課題を選ぶ | [GitHub Issues](https://github.com/pekopekojun/mcu-test-bench/issues) |

## 守ること

1. **依頼者が明示しない限り、実機を動かしません。** `--hardware`、`--flash-fw`、`mtb.gui` での実機接続、`mpremote` での書込みが該当します。
2. **合格させるために期待値・許容差・模擬モデルを変えません。** 仕様の根拠がない値は「保留」として報告します。
3. 模擬試験の合格を、実機で確認したとは書きません。[確認状況](docs/status.md)の実機欄は、依頼者が実機の記録を示したときだけ更新します。
4. `docs/tp_catalog.json` は手で編集せず、コマンドで生成します。
5. 個体の番号や COM 番号は `*.local.json` に書き、コミットしません。

## 課題の引き継ぎ

- 残課題は GitHub Issues だけで管理します。資料やコードに TODO 一覧を作りません。
- 着手前に該当する Issue の「完了条件」を読みます。満たした項目だけを報告し、PR に Issue 番号を書きます。
- 作業の範囲外で見つけた問題はその場で直さず、報告します。Issue の作成は依頼者の了承を得てから行い、現状・影響・対応案・完了条件を書きます。
- **「要判断」の Issue は、所有者の決定を確認してから着手します。**「実機が必要」の Issue は、模擬の合格だけで閉じません。

## 提出前に実行する

```sh
python -m pip install ruff==0.11.12
ruff check .
ruff format --check .
python -m mtb.catalog -o docs/tp_catalog.json
python -m pytest -q checks
python -m pytest -q tp --reports
git diff --check
```

## 場所

| パス | 内容 |
|---|---|
| `tp/` | 統合試験。`lab` の役割を使う |
| `checks/` | フレームワーク自体の検査 |
| `mtb/` | 共通 API、ドライバ、模擬、レポート |
| `pico/main.py` ／ `dut/` | Pico 側 MicroPython ／ DUT 側の診断 C コード |
| `profiles/` ／ `targets/` | 機器設定 ／ ボード設定 |

## 資料の文体

日本語の本文は「です・ます」で統一します。表の項目、見出し、図のラベルでは体言止めを使えます。略語は初出で説明するか、用語集にリンクします。文末は `checks/test_docs_style.py` で検査します。

- 1つの箇条書きには、1つのことだけを書きます。手順は番号付き、条件と対処は表にします。
- 同じ説明を複数の資料に書きません。停止時の動作は [pico_maintenance.md](docs/pico_maintenance.md#stop)、エラーの対処は [troubleshooting.md](docs/troubleshooting.md)、実機の確認状況は [status.md](docs/status.md) にだけ書き、ほかからリンクします。
