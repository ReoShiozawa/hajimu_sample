#!/bin/sh
set -eu
# Finderから起動した場合も、アプリ内の相対位置でプラグインを見つける。
cd "$(dirname "$0")/../Resources"
: "${TANABAN_DEMO:=0}"
if [ -z "${TANABAN_DB:-}" ]; then
    store="$HOME/Library/Application Support/棚番 Pro"
    (umask 077; mkdir -p "$store")
    if [ "$TANABAN_DEMO" = 1 ]; then file=demo.sqlite3; else file=inventory.sqlite3; fi
    TANABAN_DB="$store/$file"
fi
export TANABAN_DEMO TANABAN_DB
umask 077
# CSV出力の専用作業領域。既存データとは別で、終了時にだけ片づける。
temporary=$(mktemp -d "${TMPDIR:-/tmp}/tanaban-pro-XXXXXX")
export TANABAN_EXPORT_TEMP="$temporary/export.csv"
cleanup() { [ ! -f "$TANABAN_EXPORT_TEMP" ] || unlink "$TANABAN_EXPORT_TEMP"; rmdir "$temporary" || :; }
trap cleanup EXIT
../MacOS/nihongo "$PWD/app.jp"
