#!/usr/bin/env python3
"""Exercise all four exhibitions, with native contact physics but without opening a window."""
import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hajimu", default=os.environ.get("HAJIMU_BIN", "nihongo"))
    parser.add_argument("--plugin", type=Path, default=ROOT / "native/physics_lab.hjp")
    args = parser.parse_args()
    binary = shutil.which(args.hajimu)
    if not binary:
        raise SystemExit("はじむ v1.5.2 の実行ファイルを --hajimu で指定してください。")
    binary = str(Path(binary).resolve())

    # アプリ本体と同じ状態、刻み幅、ワールド、展示。画面を開かないので描画のみ除外する。
    boot = (ROOT / "src/00_boot.jp").read_text(encoding="utf-8").splitlines()
    source = "\n".join(line for line in boot if line.strip() != '取り込む "engine_3d" として G')
    # 入力モジュールの状態も実装そのものから使用する（ヘッドレスのため入力関数は実行しない）。
    for path in ("src/10_world.jp", "src/20_scenes.jp", "src/40_controls.jp", "tests/scenes_spec.jp"):
        source += "\n" + (ROOT / path).read_text(encoding="utf-8")

    with tempfile.TemporaryDirectory(prefix="hajimu-exhibitions-") as tmp:
        work = Path(tmp)
        (work / "home").mkdir()
        (work / "native").mkdir()
        shutil.copyfile(args.plugin, work / "native/physics_lab.hjp")
        (work / "spec.jp").write_text(source, encoding="utf-8")
        result = subprocess.run(
            [binary, "spec.jp"], cwd=work, env={**os.environ, "HOME": str(work / "home")},
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90,
        )
        print(result.stdout, end="")
        if result.returncode or "SCENES_OK 4" not in result.stdout.splitlines():
            raise SystemExit(result.returncode or 1)


if __name__ == "__main__":
    main()
