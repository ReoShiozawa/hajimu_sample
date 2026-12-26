#!/usr/bin/env python3
"""公式固定プラグインを検証して、隔離した一時ディレクトリから棚番を起動する。

通常起動時はネット接続しない。入手が必要な場合だけ --prepare-plugins を明示する。
"""
import argparse
import hashlib
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# 公式レジストリの実在するコミットを固定。更新時はハッシュと動作を再確認する。
REGISTRY_COMMIT = "03bac28bd350e7a15a339852fb36067872ce1cf7"
REGISTRY_URL = f"https://raw.githubusercontent.com/ReoShiozawa/hajimu/{REGISTRY_COMMIT}/registry/binaries"
MAX_PLUGIN_BYTES = 16 * 1024 * 1024
PINS = {
    ("Darwin", "arm64"): ("b5c5c1d8978717b977c0a9658cf9071c85c7640da993e3bab49d5c494287298d",
                          "b2a4c17c4852c8cb5831582beae5f39f411c0f2305d573f313e97aa9e485817d"),
    ("Linux", "x86_64"): ("94ae3d3c66bcd37ed8ca6a4317449522c4a178885f9eec1a4b8a8214583409c5",
                          "e664aa14f7418a6a0867349f624dcbe3ec594193fd6c1c2ba41191af9e415642"),
}
NAMES = ("hajimu_gui", "hajimu_sqlite")


def runtime():
    """PATHまたは利用者が指定したはじむ実行ファイルのバージョンを確認する。"""
    if os.environ.get("HAJIMU_BIN"):
        choices = [str(Path(os.environ["HAJIMU_BIN"]).expanduser())]
    else:
        choices = [shutil.which("hajimu"), shutil.which("nihongo")]
    for raw in choices:
        if not raw or not Path(raw).is_file():
            continue
        result = subprocess.run([str(raw), "--version"], text=True, capture_output=True)
        match = re.search(r'\bv?(\d+)\.(\d+)\.(\d+)', result.stdout + result.stderr)
        if result.returncode == 0 and match and tuple(map(int, match.groups())) >= (1, 5, 2):
            return Path(raw).resolve()
    raise ValueError("はじむ v1.5.2 以上の実行ファイルを HAJIMU_BIN に指定してください。")


def platform_pins():
    """プラットフォーム別のSHA-256固定値を返す。未対応環境では起動しない。"""
    pins = PINS.get((platform.system(), platform.machine().lower()))
    if pins is None:
        raise ValueError("この起動ツールは macOS arm64 または Linux x86_64 用です。")
    return pins


def file_matches(path, expected):
    """実際に読み込むファイルのSHA-256を照合する。"""
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == expected


def prepare_plugins():
    """明示された場合だけ公式GitHubから固定版を取得し、既存ファイルは上書きしない。"""
    destination = ROOT / "hajimu_packages"
    if destination.is_symlink():
        raise ValueError("hajimu_packages がシンボリックリンクのため取得を停止しました。")
    destination.mkdir(exist_ok=True, mode=0o700)
    for name, sha in zip(NAMES, platform_pins()):
        target = destination / f"{name}.hjp"
        if target.is_symlink() or target.exists():
            if not target.is_symlink() and file_matches(target, sha):
                print(f"検証済み: {name}")
                continue
            raise ValueError(f"既存の {name}.hjp は固定版と異なります。上書きはしません。")
        # SHA-256一致するまでディスク上の正式なファイル名を公開しない。
        # curlをHTTPSのみに限定して呼び出す。証明書検証を無効にしない。
        curl = shutil.which("curl")
        if not curl:
            raise ValueError("公式パッケージの取得には curl が必要です。")
        download = subprocess.run(
            [curl, "--fail", "--silent", "--show-error", "--location", "--proto", "=https",
             "--proto-redir", "=https", "--max-time", "30", "--max-filesize",
             str(MAX_PLUGIN_BYTES), f"{REGISTRY_URL}/{sha}.hjp"],
            capture_output=True,
        )
        if download.returncode != 0:
            raise ValueError(f"{name} の取得に失敗しました。ネット接続・証明書を確認してください。")
        content = download.stdout
        if len(content) > MAX_PLUGIN_BYTES or hashlib.sha256(content).hexdigest() != sha:
            raise ValueError(f"{name} のダウンロード内容が固定版と一致しません。")
        with tempfile.TemporaryDirectory(dir=destination) as temporary:
            staged = Path(temporary) / "plugin.hjp"
            staged.write_bytes(content)
            # 同一ファイルシステム上で、既存ファイルを破壊せず原子的に公開する。
            os.link(staged, target)
        print(f"取得・検証: {name}")


def plugins(only_sqlite=False):
    """固定されたハッシュのプラグインだけを探す。導入先やレジストリは任意の公開API。"""
    pins = platform_pins()
    registry_value = os.environ.get("HAJIMU_REGISTRY_DIR")
    registry = Path(registry_value).expanduser() if registry_value else None
    installed = Path(os.environ.get("HAJIMU_PACKAGES_DIR", ROOT / "hajimu_packages")).expanduser()
    found = {}
    for name, sha in zip(NAMES, pins):
        if only_sqlite and name != "hajimu_sqlite":
            continue
        paths = [installed / (name + ".hjp"), installed / name / (name + ".hjp")]
        if registry:
            paths.insert(0, registry / "binaries" / (sha + ".hjp"))
        source = next((p for p in paths if file_matches(p, sha)), None)
        if source is None:
            raise ValueError(f"{name} の固定版が見つかりません。./run.sh --prepare-plugins を実行するか、READMEの環境変数を指定してください。")
        found[name] = source.resolve()
    return found


def bundle(target, binary, native):
    """ローカル用 .app を一時フォルダで組み立て、完成後に移動する。"""
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise ValueError("Mac版の組み立てには Apple Silicon Mac が必要です。")
    if target.exists():
        raise ValueError(f"既に存在するため上書きしません: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as stage:
        app = Path(stage) / "棚番 Pro.app"
        c = app / "Contents"
        m, r = c / "MacOS", c / "Resources"
        m.mkdir(parents=True)
        libs = r / "hajimu_packages"
        libs.mkdir(parents=True)
        for name, src in native.items():
            shutil.copyfile(src, libs / (name + ".hjp"))
        shutil.copy2(binary, m / "nihongo")
        for name in ("app.jp", "台帳.jp"):
            shutil.copyfile(ROOT / name, r / name)
        shutil.copytree(ROOT / "docs/notices", r / "notices")
        shutil.copyfile(ROOT / "assets/Tanaban.icns", r / "Tanaban.icns")
        shutil.copyfile(ROOT / "README.md", r / "README.md")
        start = m / "Tanaban"
        shutil.copy2(ROOT / "tools/bundle-entry.sh", start)
        start.chmod(0o755)
        with (c / "Info.plist").open("wb") as f:
            plistlib.dump(dict(CFBundleName="棚番 Pro", CFBundleDisplayName="棚番 Pro", CFBundleExecutable="Tanaban",
                               CFBundleIdentifier="jp.hajimu.showcase.tanabanpro", CFBundlePackageType="APPL",
                               CFBundleShortVersionString="2.0.0", CFBundleVersion="2",
                               CFBundleIconFile="Tanaban.icns", NSHighResolutionCapable=True), f)
        shutil.move(str(app), target)
    print(target)


def main():
    p = argparse.ArgumentParser(description="棚番 Pro（備品台帳）")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--prepare-plugins", action="store_true", help="固定版を公式GitHubから取得・SHA-256照合（明示時のみ）")
    mode.add_argument("--test", action="store_true", help="GUIを開かず一時DBで回帰テスト")
    mode.add_argument("--smoke", action="store_true", help="一時台帳で実画面を4フレーム表示して終了")
    mode.add_argument("--build-macos", type=Path, metavar="APP", help="Mac用ローカルバンドルを組み立てる")
    p.add_argument("--demo", action="store_true", help="初回は6品のサンプルを入れ、専用DBに保存")
    p.add_argument("--db", type=Path, help="任意のDBファイル（既存の別アプリのDBは拒否）")
    p.add_argument("--screenshot", type=Path, help="--smoke 時のPPM出力")
    p.add_argument("--screen", choices=("dashboard","inventory","detail","movement","history","export"), default="dashboard", help="--smoke の画面指定")
    a = p.parse_args()
    os.umask(0o077)
    if a.screenshot and (not a.smoke or a.screenshot.exists() or a.screenshot.suffix.lower() != ".ppm"):
        p.error("--screenshot には --smoke と未使用の .ppm ファイル名が必要です。")
    if (a.test or a.smoke) and a.db:
        p.error("テストは一時台帳だけを使用します。--db は指定しないでください。")
    if a.prepare_plugins:
        prepare_plugins()
        return 0
    native = plugins(a.test)
    binary = runtime()
    if a.build_macos is not None:
        bundle(a.build_macos.resolve(), binary, native)
        return 0
    # 実行系は作業ディレクトリの hajimu_packages を探索する。
    # 一時ディレクトリだけに検証済みパッケージへのリンクを用意して起動する。
    with tempfile.TemporaryDirectory(prefix="tanaban-") as t:
        tmp = Path(t)
        libs = tmp / "hajimu_packages"
        libs.mkdir()
        for name, src in native.items():
            (libs / (name + ".hjp")).symlink_to(src)
        data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
        if sys.platform == "darwin":
            data_home = Path.home() / "Library/Application Support"
        # テストは既存台帳を使わない。通常・デモも別のファイルに分ける。
        if a.test or a.smoke:
            db = tmp / "check.sqlite3"
        elif a.db:
            db = a.db.expanduser().resolve()
            if not db.parent.is_dir():
                p.error("--db の親フォルダがありません。")
        else:
            store = data_home / "棚番 Pro"
            store.mkdir(mode=0o700, parents=True, exist_ok=True)
            db = store / ("demo.sqlite3" if a.demo else "inventory.sqlite3")
        env = dict(os.environ, TANABAN_DB=str(db), TANABAN_DEMO=str(int(a.demo)),
                   TANABAN_SMOKE=str(int(a.smoke)), TANABAN_SCREEN=a.screen, TANABAN_EXPORT_TEMP=str(tmp / "export.csv"))
        env.pop("TANABAN_SCREENSHOT", None)
        if a.screenshot:
            env["TANABAN_SCREENSHOT"] = str(a.screenshot.resolve())
        # 2つのテストスイートに、それぞれ新規DBを割り当てる。
        if a.test:
            for suite in ("db_spec", "pro_spec"):
                test_env = dict(env, TANABAN_DB=str(tmp / (suite + ".sqlite3")))
                code = subprocess.run([str(binary), str(ROOT / "tests" / (suite + ".jp"))], env=test_env, cwd=tmp).returncode
                if code:
                    return code
            return 0
        return subprocess.run([str(binary), str(ROOT / "app.jp")], env=env, cwd=tmp).returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as e:
        sys.exit(str(e))
