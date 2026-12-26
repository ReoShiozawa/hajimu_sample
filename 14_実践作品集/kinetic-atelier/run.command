#!/bin/sh
# Mac Finderから起動するための入口。ゲーム本体ははじむの atelier.jp。
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
    printf '%s\n' 'Python 3.10以上を導入し、README.mdの手順を確認してください。'
    exit 1
fi
exec python3 -B run.py
