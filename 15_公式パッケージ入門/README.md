# 公式パッケージ入門：帳票、画像、機器との通信

組み込み関数だけで実装する必要のない機能は、パッケージに任せます。この章は **はじむ v1.5.2** と公式レジストリの固定版 v0.2.0 を使う3つの小さな例です。個人データや物理機器は使用しません。

| サンプル | 学ぶこと | 結果 |
|---|---|---|
| [01_pdf_report.jp](01_pdf_report.jp) | 値の計算・配列からPDF帳票を生成 | A4 PDF、売上9,500円 |
| [02_camera_test_pattern.jp](02_camera_test_pattern.jp) | 画像の幅・高さ・縦横比 | 合成PNG、320×320 px |
| [03_serial_loopback.jp](03_serial_loopback.jp) | バイト列・分割受信・待機時間・接続の終了 | `[0, 128, 255]` が往復 |

## 準備

公式の[はじむ v1.5.2](https://github.com/ReoShiozawa/hajimu/releases/tag/v1.5.2) を使用し、ターミナルでリポジトリのルートから移動します。PDFにはCairoと日本語フォント、画像にはFFmpeg、シリアルの仮想端末にはPython 3.10以上が必要です。Apple Silicon Macの固定PDFバイナリは `/opt/homebrew/opt/cairo` のCairoを参照します。Apple Silicon用Homebrewの標準設定でCairoとFFmpegを導入してください。Linuxでは `libcairo2`、`fonts-noto-cjk`、`ffmpeg` が例です。いずれも別途用意するシステム依存です。

```sh
cd '15_公式パッケージ入門'
hajimu pkg install
hajimu pkg audit
```

`hajimu.json` と `hajimu.lock` にはパッケージの版、元コミット、対応する公式配布物（macOS arm64・Linux x64・Windows x64）のSHA-256が記録されています。インストール時のみ通信が必要です。次の例はオフラインで動作します。

## 1. 計算結果をPDFに記録する

```sh
hajimu 01_pdf_report.jp
```

![架空の売上を集計したA4 PDF](docs/pdf-preview.png)

最初に販売数と単価に値を代入し、掛け算で売上を計算します。本文を配列として作れば、PDFパッケージがページの描画と保存を担当します。終了後、同じフォルダーに `festival-report.pdf` ができます。

**演習：** 販売数を42に変え、既存PDFを別名で保存してから再実行してみましょう。合計は10,500円になります。既存ファイルを上書きしない分岐も確認しましょう。

## 2. 合成テスト画像を保存する

```sh
hajimu 02_camera_test_pattern.jp
```

![320×320ピクセルの合成テスト画像](docs/test-pattern.png)

APIの `255` は実在するカメラの番号ではなく、合成テスト映像です。画像が横長なら、正方形に収めると上下に余白ができます。このサンプルはカメラの許可を要求しません。

**演習：** 幅を640、高さを360に変更して、どこに余白が入るか考えてから、新しい名前で保存してみましょう。

## 3. バイトを仮想端末で往復させる

```sh
python3 serial_demo.py
```

`HAJIMU_BIN` または `--hajimu` で実行ファイルを指定できます。例えば `python3 serial_demo.py --hajimu /path/to/nihongo`。

```text
送信: [0, 128, 255]
受信: [0, 128, 255]
一致: 真
```

Pythonは一時的な仮想端末を作り、はじむのコードにその名前を渡します。入力引数がなければ `.jp` は機器へ接続せず案内だけを表示します。実物のポート名を直接引数にすると実機に通信しますので、この教材は必ず付属の `serial_demo.py` から試してください。Pythonと通信するだけなので、マイコンやUSB機器は必要ありません。

```text
はじむ → 3バイト送信 → 仮想端末（Python）
はじむ ← 1バイト＋2バイトに分けて返信 ← 仮想端末
```

回数制限のあるループで受信を待ち、小さな配列へ少しずつ追加します。1回の受信で全データが届くとは限りません。実際のセンサー通信では、長さや終端を決め、部分送信・切断・再接続を考慮する必要があります。

**演習：** `serial_demo.py` の返信を合計3バイトのまま、別の分割方法に変えてみましょう。一致するのはなぜでしょうか。通信内容まで変更する場合は両側の期待値をそろえます。

## 確認テスト

```sh
python3 verify.py
```

一時フォルダーでPDFとPNGの生成、合計・寸法、再実行での上書き防止、仮想端末の分割受信を検証します。PDF本文の文字抽出も必要な場合はPopplerの `pdftotext` を導入します。

Apple Silicon Macの公式版と GitHub Actions の Ubuntu 24.04 x64 で、全例の生成・再実行・仮想端末による往復を確認済みです。WindowsでのPDF・画像の実動、実物のカメラ・シリアル機器は未検証。仮想端末はmacOS/Linuxを対象とし、Windowsでは未対応です。より詳しいAPIは[PDF](https://github.com/ReoShiozawa/hajimu_pdf)、[camera](https://github.com/ReoShiozawa/hajimu_camera)、[serial](https://github.com/ReoShiozawa/hajimu_serial)を参照してください。
