#!/usr/bin/env python3
"""Run real Hajimu camera, picking and editing logic against one or both physics builds.

Example: python3 tests/run_controls.py --hajimu /path/to/nihongo --both
No GUI is opened. Nothing is installed or written in the checkout.
"""
import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("00_boot.jp", "10_world.jp", "20_scenes.jp", "40_controls.jp")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hajimu", default=os.environ.get("HAJIMU_BIN", "nihongo"))
    parser.add_argument("--both", action="store_true", help="also test the unmodified registry engine_physics 1.0.0")
    args = parser.parse_args()
    exe = shutil.which(args.hajimu)
    if not exe:
        raise SystemExit("はじむ v1.5.2 を --hajimu PATH で指定してください。")
    exe = str(Path(exe).resolve())
    version = subprocess.run([exe, "--version"], check=True, capture_output=True, text=True, timeout=10)
    if " v1.5.2" not in version.stdout:
        raise SystemExit("この試験の対象は はじむ v1.5.2 です。")
    implementations = [("atelier", ROOT / "native/physics_lab.hjp")]
    if args.both:
        implementations.append(("registry", ROOT / "hajimu_packages/engine_physics/hajimu-prebuilt.hjp"))
    # 各実装を独立プロセス・私有の一時HOMEで試す。native関数をモックに置き換えない。
    for name, binary in implementations:
        with tempfile.TemporaryDirectory(prefix="hajimu-controls-") as tmp:
            work = Path(tmp)
            (work / "native").mkdir()
            (work / "home").mkdir()
            shutil.copyfile(binary, work / "native/physics_lab.hjp")
            graphics = ROOT / "hajimu_packages/engine_3d/hajimu-prebuilt.hjp"
            shutil.copyfile(graphics, work / "native/graphics.hjp")
            parts = [(ROOT / "src" / source).read_text(encoding="utf-8") for source in SOURCES]
            # 入力側もアプリと同じ3Dプラグイン。ただしレンダラー初期化は呼ばない。
            parts[0] = parts[0].replace('取り込む "engine_3d" として G', '取り込む "./native/graphics.hjp" として G')
            parts.append((ROOT / "tests/controls_checks.jp").read_text(encoding="utf-8"))
            (work / "check.jp").write_text("\n".join(parts), encoding="utf-8")
            env = {**os.environ, "HOME": str(work / "home"), "USERPROFILE": str(work / "home")}
            run = subprocess.run([exe, "check.jp"], cwd=work, env=env, check=True,
                                 capture_output=True, text=True, timeout=45)
            print(run.stdout, end="")
            if "CONTROLS_OK 74" not in run.stdout.splitlines():
                raise SystemExit(f"{name}: 74個の検査すべてが完了しませんでした")
            print(f"{name}: 74/74")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
