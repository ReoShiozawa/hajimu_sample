#!/bin/sh
set -eu
# 起動場所ではなく、このスクリプトの位置を基準にソースを探す。
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec python3 "$HERE/tools/launcher.py" "$@"
