"""公式Webパッケージをループバック専用で起動する教材用ランチャー（macOS/Linux）。"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
WEB_SOURCE = HERE / "hajimu_packages/hajimu_web/src/hajimu_web.c"
SOURCE_HASH = "7abfb67542656c1e57126e07ba3f21718b3d58a0f9bd0eb5c5f5d03fca9b3098"
HEADER_ROOT = "https://raw.githubusercontent.com/ReoShiozawa/hajimu/1d04364cf314e8d88e856e25c92fe0a898b299d8/include"
HEADERS = {
    "hajimu_plugin.h": "cc0ef9b00fbfc26e4ed480f812ec8ba1bce65d0ddd5e6bc8d072d8209b221f5e",
    "hajimu_abi.h": "b19630dd7fe8c3c4465c4dbb20240fc5ac980e86d20eb23974dda77e8cb64850",
}
LESSONS = {"hello": "01_hello_server.jp", "api": "02_json_api.jp"}


def checked(data, sha256, name):
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError(f"{name}: 固定版と一致しません。起動を中止します。")
    return data


def build_loopback(folder):
    """待ち受け先だけ変えて一時ビルドする。インストール済みパッケージは書き換えない。"""
    code = checked(WEB_SOURCE.read_bytes(), SOURCE_HASH, WEB_SOURCE.name)
    before = b"addr.sin_addr.s_addr = INADDR_ANY;"
    if code.count(before) != 1:
        raise ValueError("待ち受け設定を確認できません。")
    (folder / "server.c").write_bytes(code.replace(before, b"addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);"))
    for name, digest in HEADERS.items():
        data = subprocess.check_output(["curl", "--fail", "--silent", "--show-error",
                                        "--proto", "=https", "--max-time", "20", f"{HEADER_ROOT}/{name}"])
        (folder / name).write_bytes(checked(data, digest, name))
    link = "-dynamiclib" if sys.platform == "darwin" else "-shared"
    subprocess.run(["cc", "-std=gnu11", "-O2", "-fPIC", link, "server.c", "-o",
                    "web_loopback.hjp", "-lz", "-lpthread"], cwd=folder, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lesson", choices=LESSONS)
    parser.add_argument("--hajimu", default="hajimu", help="はじむ v1.5.2 実行ファイル")
    args = parser.parse_args()
    if sys.platform not in {"darwin", "linux"}:
        parser.error("このランチャーは macOS/Linux 向けです。ルート表示は Windows でも実行できます。")
    runtime = shutil.which(args.hajimu)
    if not runtime or not all(shutil.which(tool) for tool in ("cc", "curl")) or not WEB_SOURCE.is_file():
        parser.error("この章で hajimu pkg install を実行し、はじむ・cc・curl を用意してください。")
    with tempfile.TemporaryDirectory(prefix="hajimu-web-") as scratch:
        folder = Path(scratch)
        build_loopback(folder)
        # 信頼したローカルビルドを相対パスで直接読み込む。標準配布版で待ち受ける経路はない。
        sample = (HERE / LESSONS[args.lesson]).read_text(encoding="utf-8")
        original = '取り込む "hajimu_web" として ウェブ'
        if sample.count(original) != 1:
            raise ValueError("読み込むパッケージを特定できません。")
        sample = sample.replace(original, '取り込む "./web_loopback.hjp" として ウェブ')
        tail = '\nもし ウェブ.起動() == 偽 なら\n    終了(1)\n終わり\n'
        (folder / "lesson.jp").write_text(sample + tail, encoding="utf-8")
        print("起動先: http://127.0.0.1:8080/ （終了: Ctrl+C）", flush=True)
        return subprocess.run([os.path.abspath(runtime), "lesson.jp"], cwd=folder).returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(0)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"起動できませんでした: {error}")
