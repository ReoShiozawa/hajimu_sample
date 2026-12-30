# 16 実用パッケージ

はじむ v1.6.0 と公式パッケージ16本（各 v0.2.0）を使います。インストール後は外部サービスやAPIキーなしで動作します。

## 準備

[実行環境と個別の依存一覧](https://reoshiozawa.github.io/hajimu-document/pages/packages.html) を確認し、このフォルダーで実行してください。処理系名が nihongo の場合は hajimu を読み替えます。

- macOS arm64: `brew install libsodium openssl@3 icu4c@78 libyaml`
- Ubuntu 24.04 x64: `sudo apt install libcurl4t64 libsodium23 libicu74 libyaml-0-2 libssl3t64 libxml2 libopenblas0`
- Windows x64: MSYS2 UCRT64 の curl, libsodium, icu, libyaml, openssl, libxml2, openblas と Microsoft Visual C++ Redistributable x64。UCRT64 の bin を PATH に追加します。

```sh
hajimu pkg install
hajimu 01_http.jp
```

同梱の hajimu.lock を使います。登録名が見つからない場合は[署名付きの新しい索引を使う手順](https://reoshiozawa.github.io/hajimu-document/pages/packages.html#hajimu_http)を参照してください。

## 入力を変えて使う3つのツール

### [図書室の案内を検索](search.jp)

`hajimu search.jp` で「予約」と入力すると、該当する段落番号と本文、段落ごとの件数、合計（2段落、3件）が出ます。[notes.html](notes.html) を自分のUTF-8文書に差し替えれば、各 p 要素を単位に検索できます。見出しや属性は対象外です。

### [明日の注文数を見積もる](demand.jp)

`hajimu demand.jp` で予想来客数に 40 を入力すると、架空の売上データから約20件と予測します。[sales.csv](sales.csv) は見出し付き、来客数と注文数の順で古い日から5日以上、各値0〜100000。最後の1日は学習から外し、回帰と過去平均の絶対誤差を比較します。1日だけの比較は精度の保証にはなりません。訓練範囲外の予測には特に注意してください。

### [質量と物質量を相互換算](mass.jp)

`hajimu mass.jp` で H2O、mol、2 を順に入力すると36.03 gと元素別の質量百分率を表示します。CO2、g、44.009 なら1 molです。単位は入力側を指定します。量は正の半角十進数（整数部10桁、小数部12桁まで）です。

## 1本ずつ試す

| ソース | 確認できること |
| --- | --- |
| [01_http.jp](01_http.jp) | クエリ追加(URL, 組の配列) は A&B を A%26B に変換。通信は発生しません。 |
| [02_crypto.jp](02_crypto.jp) | 鍵と付加データ「注文:42」が同じ場合に元の文が戻ります。例の鍵は実行ごとに生成し、保存しません。 |
| [03_datetime.jp](03_datetime.jp) | UTC の元日18時は東京では翌日3時です。解析時にもタイムゾーンを指定します。 |
| [04_log.jp](04_log.jp) | events.jsonl に1行追記し、成功時に真を表示。書き込み可能な作業場所で実行します。 |
| [05_config.jp](05_config.jp) | 重ね合わせ(既定値, 上書き値) で port だけを9000に変更し、debug は偽のままです。 |
| [06_auth.jp](06_auth.jp) | PKCEの検証子から43文字のチャレンジを生成。認可やトークン交換は行いません。 |
| [07_html.jp](07_html.jp) | テキスト列(文書ハンドル, セレクター) でリストの直下から東京・京都を順に抽出します。 |
| [08_onnx.jp](08_onnx.jp) | 推論後の処理だけを試します。最大スコア4の列番号は0始まりで1。モデルは不要です。 |
| [09_science.jp](09_science.jp) | 求根(関数, 下限, 上限) で x²−5 が0になる点を探索。結果は約2.23607です。 |
| [10_japanese.jp](10_japanese.jp) | 半角カナを「ぷろぐらみんぐ」に、促音を含む「がっこう」を gakkou に変換します。 |
| [11_stats.jp](11_stats.jp) | 待ち時間の平均は12、中央値は4。46という外れ値の影響を比較できます。 |
| [12_linalg.jp](12_linalg.jp) | solve(係数行列, 右辺) で連立方程式を解きます。解は [2, 3] です。 |
| [13_nn.jp](13_nn.jp) | 隠れ層なしの回帰で y=2x+1 を学習。入力1.5の予測は約4です。 |
| [14_chemistry.jp](14_chemistry.jp) | CO2 のモル質量は44.009 g/mol。質量百分率は炭素約27.29%、酸素約72.71%です。 |
| [15_features.jp](15_features.jp) | 訓練表で前処理を学習し、新しい行に適用します。気温15は平均に等しく、変換後は0です。 |
| [16_signal.jp](16_signal.jp) | 移動平均(数列, 窓幅) の結果は [2, 4, 4, 4, 2]。単発のピークが平滑化されます。 |

## 一括検証

`python3 verify.py hajimu` で各例の出力とツールの入力検査を確認できます。テストはパッケージを含めて一時ディレクトリにコピーします。配布時の notes.html と sales.csv を使ってください。
