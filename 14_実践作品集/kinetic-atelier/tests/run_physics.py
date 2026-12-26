#!/usr/bin/env python3
"""Run headless regression tests against the same world source and native ABI as the app."""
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
    opts = parser.parse_args()
    executable = shutil.which(opts.hajimu)
    if executable is None:
        raise SystemExit("はじむ v1.5.2 の実行ファイルを --hajimu で指定してください")
    exe = str(Path(executable).resolve())
    with tempfile.TemporaryDirectory(prefix="hajimu-kinetic-qa-") as tmp:
        work = Path(tmp)
        (work / "home").mkdir()
        (work / "native").mkdir()
        shutil.copyfile(opts.plugin, work / "native/physics_lab.hjp")
        prefix = '取り込む "./native/physics_lab.hjp" として P\n変数 state={"gravity":-9.81,"selected":-1}\n'
        script = prefix + (ROOT / "src/10_world.jp").read_text() + (ROOT / "tests/physics_spec.jp").read_text()
        (work / "spec.jp").write_text(script, encoding="utf-8")
        subprocess.run([exe, "spec.jp"], cwd=work, env={**os.environ, "HOME": str(work / "home")},
                       check=True, timeout=30)


if __name__ == "__main__":
    main()
