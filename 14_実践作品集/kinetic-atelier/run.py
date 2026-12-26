#!/usr/bin/env python3
"""Start the real Hajimu application; no simulation or rendering in Python."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

from build import ROOT, build

RELEASE = "1.5.2"
MAC_RUNTIME_SHA256 = "57125a4daec9415a8f5956e8d99f6013084a99eccddf2810143f7de85658bb32"
EXPECTED = {"engine_3d": "2.0.0", "engine_physics": "1.0.0"}


def resolve_runtime(explicit: str | None) -> Path:
    """Use the exact runtime we tested. Never replace the user's global binary."""
    requested = explicit or os.environ.get("HAJIMU_BIN")
    candidates = [requested] if requested else [
        str(ROOT / ".working" / "runtime" / "hajimu"),
        shutil.which("hajimu"),
        shutil.which("nihongo"),
    ]
    for item in candidates:
        if not item:
            continue
        file = Path(item).expanduser().resolve()
        if not file.is_file():
            continue
        if platform_key() == "macos-arm64" and hashlib.sha256(file.read_bytes()).hexdigest() != MAC_RUNTIME_SHA256:
            continue
        try:
            version = subprocess.run([str(file), "--version"], capture_output=True,
                                     text=True, timeout=10, check=True)
        except (OSError, subprocess.SubprocessError):
            continue
        if re.search(r"\bv" + re.escape(RELEASE) + r"\b", version.stdout):
            return file
    raise RuntimeError(f"はじむ v{RELEASE} が必要です。公式版を --hajimu PATH で指定してください。")


def platform_key() -> str:
    system, machine = platform.system(), platform.machine().lower()
    if system == "Darwin" and machine in {"arm64", "aarch64"}:
        return "macos-arm64"
    if system == "Linux" and machine in {"x86_64", "amd64"}:
        return "linux-x64"
    if system == "Windows" and machine in {"x86_64", "amd64"}:
        return "windows-x64"
    raise RuntimeError(f"公式配布バイナリの対象外です: {system} {machine}")


def local_environment() -> dict[str, str]:
    """Keep package manager/cache state within the project, not ~/.hajimu."""
    env = os.environ.copy()
    home = ROOT / ".working" / "home"
    home.mkdir(parents=True, exist_ok=True)
    env["HOME"] = str(home)
    if os.name == "nt":
        env["USERPROFILE"] = str(home)
    return env


def validate_packages() -> None:
    """Check precise package versions and the registry binary hashes in the lock."""
    lock = json.loads((ROOT / "hajimu.lock").read_text(encoding="utf-8"))["packages"]
    key = platform_key()
    for name, version in EXPECTED.items():
        package = ROOT / "hajimu_packages" / name
        manifest = package / "hajimu.json"
        if not manifest.is_file():
            raise RuntimeError(f"{name} が未導入です。--setup を実行してください。")
        if json.loads(manifest.read_text(encoding="utf-8"))["version"] != version:
            raise RuntimeError(f"{name} は登録版 {version} が必要です。")
        entry = package / "hajimu-prebuilt.hjp"
        if not entry.is_file():
            raise RuntimeError(f"{name} の配布バイナリがありません。")
        actual = hashlib.sha256(entry.read_bytes()).hexdigest()
        if actual != lock[name][key]:
            raise RuntimeError(f"{name} の SHA-256 が固定された登録版と一致しません。")


def validate_local_physics() -> None:
    """Reject accidental binary corruption or a package built for another platform."""
    native = ROOT / "native" / "physics_lab.hjp"
    receipt = json.loads(native.with_suffix(".json").read_text(encoding="utf-8"))
    if receipt["platform"] != platform_key():
        raise RuntimeError("ローカル物理ライブラリはこの環境用ではありません。native/README.md を参照してください。")
    if hashlib.sha256(native.read_bytes()).hexdigest() != receipt["sha256"]:
        raise RuntimeError("ローカル物理ライブラリの SHA-256 がビルド記録と一致しません。")


def command() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Kinetic Atelier / はじむ物理工房")
    parser.add_argument("--hajimu", metavar="PATH", help="公式はじむ v1.5.2 の実行ファイル")
    parser.add_argument("--setup", action="store_true", help="固定した公式パッケージをこのプロジェクトに導入（通信あり）")
    parser.add_argument("--scene", type=int, choices=range(1, 5), default=1, help="起動シーン")
    parser.add_argument("--frames", type=int, default=0, help="実描画フレーム数の上限（0=対話起動、試験用）")
    return parser


def main() -> int:
    args = command().parse_args()
    if not 0 <= args.frames <= 100000:
        command().error("--frames must be between 0 and 100000")
    try:
        runtime = resolve_runtime(args.hajimu)
        env = local_environment()
        if args.setup:
            # 明示的なセットアップのみ通信する。配布済みの固定manifest/lockを維持。
            subprocess.run([str(runtime), "pkg", "install"], cwd=ROOT, env=env, check=True)
            subprocess.run([str(runtime), "pkg", "audit"], cwd=ROOT, env=env, check=True)
            validate_packages()
            print("公式パッケージの導入と署名・ハッシュ照合が完了しました。")
            return 0
        validate_packages()
        validate_local_physics()
        script = build()
        return subprocess.run([str(runtime), script.name, str(args.scene), str(args.frames)],
                              cwd=ROOT, env=env, check=False).returncode
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"起動できません: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
