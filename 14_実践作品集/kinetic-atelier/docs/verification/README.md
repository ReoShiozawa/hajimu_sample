# 実機検証記録

2026年12月26日、Apple Silicon Mac、はじむ v1.5.2 配布バイナリで検証。

- 配布版の構文解析：成功。
- クリーンな別ディレクトリで公式2パッケージのセットアップ・固定版監査：成功。
- 物理エンジンの回帰テスト：21項目成功。
- 操作の回帰テスト：74項目、同梱の補正版・公式登録版それぞれで成功。
- 展示の回帰テスト：26項目成功。各展示を240 Hzで30秒、計28,800刻み進め、循環、連鎖、ジョイント、床上での安定等を確認。
- 実アプリ：4つの展示すべてのGPU描画、実際のキーによる切替、各350フレームで正常終了。画像は実ウィンドウから取得。

[描画試験結果](native-frames.json)と[使用したソース・バイナリのハッシュ](native-build.json)を添付する。
画面の撮影は本作品のウィンドウだけを対象とする。

[実際の16キー操作・ポインター操作の記録](../native-qa.json)も同梱。工作台の物体追加・削除、停止・単一刻み、重力・時間倍率変更、ヘルプ、リセット、終了を確認。

## 上流パッケージへの報告

- engine_physics: [Issue #1](https://github.com/ReoShiozawa/hajimu_engine_physics/issues/1)、[PR #2](https://github.com/ReoShiozawa/hajimu_engine_physics/pull/2)。PRは同梱補正版からさらに接触点の処理を改善し、12ケースのC回帰テストを追加。
- engine_3d: [Issue #1 (ブルーム)](https://github.com/ReoShiozawa/hajimu_engine_3d/issues/1)、[Issue #2 (RGB行ずれ)](https://github.com/ReoShiozawa/hajimu_engine_3d/issues/2)、[PR #4](https://github.com/ReoShiozawa/hajimu_engine_3d/pull/4)。[Issue #3 (マルチオブジェクトの影)](https://github.com/ReoShiozawa/hajimu_engine_3d/issues/3) は別途設計上の対応が必要。
- 本作の配布は、検証済みの固定グラフィックス配布物と同梱の物理補正版を使用。PRは未マージであり、公式パッケージの配布物更新ではない。
