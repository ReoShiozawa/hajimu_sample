# Discord の投稿に返事をする

いきなり Bot をオンラインにする必要はありません。「どの投稿に、何と返すか」を決める部分は、はじむだけで作れます。

## 1. 投稿を四つ流してみる

このフォルダー内で次を実行します。パッケージもトークンも不要です。

```sh
hajimu 01_hello_bot.jp
```

```text
無視: 普通の会話
こんにちは、あおいさん！
知らないコマンドです。!ヘルプ をどうぞ。
無視: ボットの投稿
```

[投稿の見本](01_hello_bot.jp)は「著者」と「内容」を持つ辞書です。[返信の規則](lib/reply.jp)は投稿を受け取り、文字列か `無` を返します。自動返信どうしが会話し続けないよう、著者が Bot のときはコマンドを調べる前に抜けます。人の投稿には「ボット」キー自体がない場合もあります。

**変えてみる：** `!時刻表` に「放送は12:30から」と返す条件を、未知コマンドの判定より前に追加してみましょう。普通の会話や Bot に誤って答えないことも確かめます。

```sh
hajimu tests/reply_spec.jp
```

## 2. 同じ規則を本物の Bot につなぐ（任意）

[02_connect_bot.jp](02_connect_bot.jp) は `hajimu_discord` **2.3.1** の接続例です。この章で登録版を取得し、固定状態を確認します。下の手順だけではログインも送信もしません。

```sh
hajimu pkg install
hajimu pkg audit
hajimu 02_connect_bot.jp
```

実際に接続する場合だけ、**自分が管理するテストサーバー**で次の準備をします。

1. [Discord Developer Portal](https://discord.com/developers/applications) で自分の Bot を用意し、**Message Content Intent** を有効にします。テストチャンネルの表示、履歴の閲覧、メッセージ送信ができるようにし、管理者権限は与えません。
2. トークンはOSや開発環境の秘密入力機能で環境変数 `DISCORD_TOKEN` に設定します。ソース、スクリーンショット、シェルの履歴、Git に残さないでください。
3. macOS/Linux は `HAJIMU_DISCORD_CONNECT=1 hajimu 02_connect_bot.jp`。PowerShell は `$env:HAJIMU_DISCORD_CONNECT="1"; hajimu 02_connect_bot.jp`。テストチャンネルで `!こんにちは` と打ちます。止めるには Ctrl+C。専用のターミナルを閉じると、そのセッションだけに設定した変数は消えます。

確認した範囲はオフラインの返信規則、登録版の読み込み、接続しない既定経路、トークン未設定時の停止までです。外部アカウントへの接続・送信は確認していません。

[公式パッケージの検証版](https://github.com/ReoShiozawa/hajimu_discord/tree/cad2985c62905983c4153511d3afc6baeeb2e7c2)
