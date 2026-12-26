#!/usr/bin/env python3
"""この作品で使う3個の拡張パッケージだけを公式レジストリから取得する。

再現性のため配布元のコミットとSHA-256を固定し、ローカルの.pluginsに保存。
グローバル環境にパッケージをインストールしたり変更したりしない。
"""
from pathlib import Path
import hashlib
import os
import ssl
import sys
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from run import BASE, lock, target

# registryの特定コミットを指定し、最新版の変化による再現性低下を防ぐ。
REVISION = "965ec4f541742fc671fe8a037c6bb11add81e944"


def main():
    platform_key = target()
    tls = ssl.create_default_context()
    # python.org版macOS PythonでCA束が未設定でも、OSの公開CAを使用する。
    if sys.platform == "darwin" and not os.environ.get("SSL_CERT_FILE") and Path("/etc/ssl/cert.pem").is_file():
        tls.load_verify_locations(cafile="/etc/ssl/cert.pem")
    # 既に正しい配布物があればネットワークを使わず再利用する。
    cache = BASE / ".plugins"
    cache.mkdir(exist_ok=True)
    for name, info in lock().items():
        digest = info[platform_key]
        path = cache / (digest + ".hjp")
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            print("取得済み:", name)
            continue
        url = f"https://raw.githubusercontent.com/ReoShiozawa/hajimu/{REVISION}/registry/binaries/{digest}.hjp"
        # TLS証明書の検証を有効にしたHTTPSで取得。上限も設定しておく。
        max_size = 32 * 1024 * 1024
        with urlopen(url, timeout=45, context=tls) as response:
            data = response.read(max_size + 1)
        if len(data) > max_size:
            raise ValueError("配布物のサイズが想定外です: " + name)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("配布物の照合に失敗: " + name)
        # ハッシュ一致を確認してから一時ファイルに書き、完成品を名前変更する。
        with NamedTemporaryFile(dir=cache, delete=False) as raw:
            raw.write(data)
            tmp = Path(raw.name)
        try:
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                tmp.unlink()
        print(f"準備完了: {name} {info['version']}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        sys.exit("取得できませんでした: " + str(exc))
