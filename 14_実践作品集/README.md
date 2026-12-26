# はじむ実践作品集

文法を覚えたあと、実際に役立つものを作るための3つの教材です。日本語のプログラミング言語「[はじむ](https://github.com/ReoShiozawa/hajimu)」と公式ネイティブパッケージを使います。

| 作品 | 学べること | 利用するパッケージ |
|---|---|---|
| [文化祭の採算帳 Pro](data-analysis/) | CSV、集計、損益分岐点、Excel、グラフ、入力検証 | dataframe / plot / jp_cel |
| [棚番 Pro](desktop-inventory/) | GUI、イベント処理、データベース、トランザクション、バックアップ | GUI / SQLite |
| [振り子実験室 Pro](python-science/) | 数値計算、回帰分析、不確かさ、訓練・評価の分離、Python連携 | Python |

## 作品

### 文化祭の採算帳 Pro

架空の文化祭の売上を集計し、店舗ごとの予算・利益を比較します。Excel帳票とオフラインHTMLを出力します。

[教材・実行手順](data-analysis/README.md) ｜ [はじむの集計コード](data-analysis/report.jp)

![架空の文化祭の売上とグラフ](docs/sales.png)

### 棚番 Pro

学校や部活動の備品を登録し、入庫・出庫・履歴管理を行うローカルのデスクトップアプリです。

[教材・実行手順](desktop-inventory/README.md) ｜ [データベース処理](desktop-inventory/台帳.jp) ｜ [画面処理](desktop-inventory/app.jp)

![練習台帳の在庫画面](desktop-inventory/docs/inventory.png)

### 振り子実験室 Pro

高校物理の振り子を題材に、回帰モデルを比較し、未使用の長さの測定を予測します。図、CSV、JSON、HTMLを出力します。

[教材・実行手順](python-science/README.md) ｜ [はじむの解析コード](python-science/pendulum.jp)

![合成データによる物理モデルの比較](docs/science.png)

## はじめ方

1. はじむ v1.5.2 以上と Python 3.10 以上を用意してください。はじむのインストールは[公式リリース](https://github.com/ReoShiozawa/hajimu/releases)を参照します。
2. 各作品のREADMEで、対応するOSと固定版のパッケージ、実行時依存ライブラリの準備を確認してください。配布物は既知のSHA-256と照合して使います。
3. まずサンプルを実行し、結果を見てからコードに進みましょう。

```sh
git clone https://github.com/ReoShiozawa/hajimu_sample.git
cd hajimu_sample/14_実践作品集

# 現在のPythonと、PATH上のはじむを確認（設定変更・通信なし）
python3 launch.py doctor

# 各作品のREADMEの依存準備を済ませてから
python3 launch.py sales --open
python3 launch.py inventory --demo
python3 launch.py science --open
```

必要に応じて、環境変数 `HAJIMU_BIN` に実行ファイル、`HAJIMU_REGISTRY_DIR` に公式配布物を準備したレジストリの場所を指定します。OSやCPUにより使えるネイティブパッケージが異なります。

Macでは準備後に `はじむ作品集.command` をFinderで開いても作品が選べます。ターミナルからは個別のコマンドでも実行できます。

```sh
python3 launch.py sales --csv "売上.csv" --budget "予算.csv" --open
python3 launch.py science --csv "測定.csv" --length-resolution-mm 1 --time-resolution-s 0.01 --open
python3 launch.py inventory
```

- 集計・実験の成果物は「書類/はじむ実践作品・出力」以下に実行ごとの別フォルダーを作ります。親フォルダーは `--dest` で変更できます。
- 棚番の練習データと通常の台帳は別に保存します。ローカルでの学習・動作確認に使い、重要なデータは別途バックアップしてください。
- サンプルはすべて架空・合成です。依存準備以外の通常処理はオフラインで動きます。

## 学習の進め方

最初からすべてのソースを読む必要はありません。まず各教材のREADMEの「コードを読む順番」と演習を使い、入力を変える、関数を1つ読む、機能を1つ追加する、テストを書く、の順序で進めます。

| 段階 | 取り組むこと |
|---|---|
| 1. 動かす | サンプルを実行し、CSVの値や在庫・測定結果を1件変えて結果を比較 |
| 2. 読む | はじむの関数、データ構造、境界のチェックを追い、処理の流れを図にする |
| 3. 改造する | 集計条件、入力項目、モデルなど、1つの機能を加える |
| 4. 検証する | 正常・境界・異常データで期待結果を先に考え、自動テストを追加 |

[実践作品の読み方・テストの考え方](docs/学習ガイド.md)も参考にしてください。

3作品とも、はじむのスクリプトと公式パッケージを中核にしています。Pythonは起動・入出力や表示、振り子の統計処理などを担当し、HTML/CSS/JavaScriptは表示と操作を担当します。どの責務をどの言語に任せるかも学習対象です。

## コードの構成

- `launch.py`：共通起動。個別作品の計算や保存は行わない。
- `はじむ作品集.command`：macOS向け作品選択メニュー。
- 各作品の `README.md`：動かす手順、コードの読み方、演習。
- 各作品の `tests/`：正常ケースだけでなく境界・異常ケースも検査する例。
- [検証結果](検証結果.md)：検証した環境と未検証の範囲。

## ライセンスと注意事項

このリポジトリのオリジナルソースは[MIT License](../LICENSE)です。同梱の第三者ライセンス文書および各公式パッケージのライセンスはそれぞれの条件に従います。ネイティブライブラリ、生成したMacアプリ、利用者のデータベースはリポジトリに含めません。

macOS（Apple Silicon）を主な検証環境とした教育用教材です。実環境での長期間の業務運用、他OSの完全互換性、モデルの実測精度を保証するものではありません。
