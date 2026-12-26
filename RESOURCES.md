# 公式資料の使い分け

| 知りたいこと | 開く資料 |
|---|---|
| 今使っている構文の意味 | [はじむ公式ドキュメント](https://reoshiozawa.github.io/hajimu-document/) |
| ブラウザで基礎から学びたい | [Hajimu Bridge](https://hajimu.jp/)（このリポジトリのネイティブ作品とは別の学習環境） |
| このサンプル集と同じ処理系を入れたい | [はじむ v1.5.2 の配布物・変更履歴](https://github.com/ReoShiozawa/hajimu/releases/tag/v1.5.2) |
| 処理系のソースや導入方法を知りたい | [はじむ本体](https://github.com/ReoShiozawa/hajimu)、[v1.5.2 時点のソース](https://github.com/ReoShiozawa/hajimu/tree/v1.5.2) |
| どんな追加機能があるか調べたい | [公式パッケージ一覧](https://reoshiozawa.github.io/hajimu-document/pages/packages.html) |
| サンプルが実際に想定する版・起動方法を確認したい | [実行方法ガイド](00_実行方法ガイド.md)と各章のREADME。処理系の開発中の版と教材の対象版は区別します。 |

## 題材から調べる

PDF・画像・機器との通信を一つずつ試したい場合は[公式パッケージ入門](15_公式パッケージ入門/)へ。PDFの出力、実カメラを使わないテスト画像、仮想端末での送受信を小さく試せます。

- **Web・Bot・画面**：[hajimu_web](https://github.com/ReoShiozawa/hajimu_web)、[hajimu_discord](https://github.com/ReoShiozawa/hajimu_discord)、[hajimu_gui](https://github.com/ReoShiozawa/hajimu_gui)。
- **データ分析・表計算**：[dataframe](https://github.com/ReoShiozawa/hajimu_dataframe)、[plot](https://github.com/ReoShiozawa/hajimu_plot)、[表計算](https://github.com/ReoShiozawa/hajimu_cel)。[採算帳のソース](14_実践作品集/data-analysis/report.jp)で組み合わせ方を読めます。
- **台帳・科学計算**：[SQLite](https://github.com/ReoShiozawa/hajimu_sqlite)、[Python連携](https://github.com/ReoShiozawa/hajimu_python)。[作品集](14_実践作品集/)には入出力例とテストがあります。
- **3D・物理**：[engine_3d](https://github.com/ReoShiozawa/hajimu_engine_3d)、[engine_physics](https://github.com/ReoShiozawa/hajimu_engine_physics)。[物理工房](14_実践作品集/kinetic-atelier/)はこの作品用に補正した物理ビルドを使います。登録版との差と再ビルド手順は[作品内の説明](14_実践作品集/kinetic-atelier/native/README.md)にあります。

操作や関数を調べるときは、まず教材側のファイル名と対象版を確認し、同じ版の公式資料と見比べてください。教室で教材を変更した場合は、[検証方法](tests/README.md)で出力を再確認できます。
