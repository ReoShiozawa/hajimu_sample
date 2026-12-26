"""公式はじむ本体と Python 連携プラグインの準備・検証。

実験コードとは別にすることで、科学計算の説明と環境設定の説明を分離する。
通常の実験実行時はここからダウンロードを行わない。
"""

import argparse
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
DEFAULT_REGISTRY = HERE / ".runtime" / "registry"

# 公式レジストリの公開スナップショットを固定する。
# バージョン名だけでは配布物を一意に同定できないため、OS/CPU別の
# SHA-256も固定し、取得時と実験開始時の両方で照合する。
REGISTRY_COMMITS = {
    "0.3.1": "5396214d4f231738f3c9400f1c3a43f7590ec5a0",
    "0.3.0": "965ec4f541742fc671fe8a037c6bb11add81e944",
}
PINS = {
    "0.3.1": {
        "macos-arm64": "58f9598c3f88b410839a6170d10c04ca687f5e3ff9d23c2bc6659fc3cc85e756",
        "linux-x64": "0c16e1e176a3ca734fbc4b7d8601bff61a65f4a0d5f25c3ebce78d897c5980ce",
        "windows-x64": "7df4fda9797d5a5830ecdc6789a6018480c6b3483bfb3c33f4fa5a8b36e86dc8",
    },
    "0.3.0": {
        "macos-arm64": "879e097783517ee2149705a76a7eb5a91baf41559a7e1803331d81aca26828a2",
        "linux-x64": "53d8394aa67076a0000b8de39c22b48527267c766b5e27c21fdc03179bd0a697",
        "windows-x64": "6be3611c1128faf3f5702465ea76e602cde9dbad341e95e953870ca98e8632d3",
    },
}


def sha256(path: Path) -> str:
    """ファイルのバイト列の識別子を求める。内容改変の検出に使う。"""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def platform_digest(version: str) -> str:
    systems = {"Darwin": "macos", "Linux": "linux", "Windows": "windows"}
    architectures = {
        "aarch64": "arm64", "arm64": "arm64",
        "amd64": "x64", "x86_64": "x64",
    }
    system = systems.get(platform.system())
    architecture = architectures.get(platform.machine().lower())
    digest = PINS[version].get(f"{system}-{architecture}")
    if not digest:
        raise ValueError("このOS・CPU向けの固定済み配布物はありません。")
    return digest


def prepare_plugin(version: str) -> Path:
    """利用者が明示的に実行したときだけ、固定公式配布物を取得する。"""
    digest = platform_digest(version)
    path = DEFAULT_REGISTRY / "binaries" / (digest + ".hjp")
    if path.exists():
        if sha256(path) != digest:
            raise ValueError("既存プラグインのハッシュが一致しません。ファイルを確認してください。")
        return path

    commit = REGISTRY_COMMITS[version]
    # 入力で任意のURLを渡すことはできない。固定公式コミットだけを参照する。
    url = (
        "https://raw.githubusercontent.com/ReoShiozawa/hajimu/"
        f"{commit}/registry/binaries/{digest}.hjp"
    )
    # 誤った応答を大きなファイルとして保存しないため取得量を制限する。
    limit = 32 * 1024 * 1024
    with urlopen(url, timeout=30) as response:
        content = response.read(limit + 1)
    if len(content) > limit or hashlib.sha256(content).hexdigest() != digest:
        raise ValueError("公式プラグインのSHA-256が一致しません。保存しません。")

    path.parent.mkdir(parents=True, exist_ok=True)
    # xモードにより既存ファイルを上書きしない。ハッシュ確認済みのバイト列のみ保存。
    with path.open("xb") as file:
        file.write(content)
    return path


def find_artifacts(version: str) -> tuple:
    """プラグインの同一性と本体バージョンを検証して実行に渡す。

    単体コピーやGit clone直後でも動くよう、PATHと明示設定のみを使う。
    指定された環境変数が間違っていても、別の意図しない本体に切り替えない。
    """
    digest = platform_digest(version)
    registry = Path(
        os.environ.get("HAJIMU_REGISTRY_DIR", str(DEFAULT_REGISTRY))
    ).expanduser()
    if (registry / "registry").is_dir():
        registry = registry / "registry"
    plugin = registry / "binaries" / (digest + ".hjp")
    if not plugin.is_file() or sha256(plugin) != digest:
        raise ValueError(
            f"hajimu_python {version} の検証済み配布物が見つかりません。"
            " python3 runtime.py で準備するか、"
            "HAJIMU_REGISTRY_DIR で公式registryフォルダーを指定してください。"
        )

    requested = os.environ.get("HAJIMU_BIN")
    candidates = [requested] if requested else [
        shutil.which("hajimu"),
        shutil.which("nihongo"),
    ]
    for candidate in candidates:
        if not candidate:
            continue
        binary = Path(candidate).expanduser().resolve()
        if not binary.is_file():
            continue
        result = subprocess.run(
            [str(binary), "--version"], text=True,
            capture_output=True, timeout=8,
        )
        match = re.search(r"v?(\d+)\.(\d+)\.(\d+)", result.stdout)
        if (
            result.returncode == 0
            and match
            and tuple(map(int, match.groups())) >= (1, 5, 2)
        ):
            return binary, plugin, digest, match.group(0)
    raise ValueError(
        "はじむ v1.5.2以上が必要です。"
        "HAJIMU_BIN に実行ファイルのパスを指定してください。"
    )


def main():
    parser = argparse.ArgumentParser(description="公式Python連携プラグインの取得とSHA-256確認")
    parser.add_argument("--plugin-version", choices=PINS, default="0.3.1")
    args = parser.parse_args()
    path = prepare_plugin(args.plugin_version)
    print(f"検証済みプラグイン: {path}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        print(f"エラー: {exc}", file=sys.stderr)
        sys.exit(2)
