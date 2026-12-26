#!/usr/bin/env python3
"""Build only the sandbox's pinned, locally patched physics plugin. No network or installation."""

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PHYSICS = {
    "src/phys.c": "e5ebef239f46c2a17d8068fa10b1ed4554029d54565a78ddb8437a09d376cf97",
    "src/plugin.c": "2fabf0b814fcffc3309b19a44fc776d006ca114d5dfc20787b56170afb771091",
    "include/phys.h": "aa51b339ac8f407569a3f9e0acd8c3251c81fef2e29fda5afaaa0fb2d5dde1d1",
}
SDK = {
    "include/hajimu_plugin.h": "cc0ef9b00fbfc26e4ed480f812ec8ba1bce65d0ddd5e6bc8d072d8209b221f5e",
    "include/hajimu_abi.h": "b19630dd7fe8c3c4465c4dbb20240fc5ac980e86d20eb23974dda77e8cb64850",
}
PATCHED_C = "9149acb67a6b8da1c18804d1e2a0216f5881d2958eef6c7dee6719a4362e5219"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_verified(source, target, manifest):
    for name, expected in manifest.items():
        src = source / name
        if not src.is_file() or sha(src) != expected:
            raise SystemExit(f"固定版のソースと一致しません: {name}")
        dst = target / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--physics-source", type=Path, required=True, help="engine_physics@8285a387")
    parser.add_argument("--sdk", type=Path, required=True, help="hajimu@v1.5.2")
    parser.add_argument("--cc", default="cc", help="C11 compiler; Windows uses MinGW-w64")
    parser.add_argument("--output", type=Path, default=HERE / "physics_lab.hjp")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="hajimu-physics-build-") as tmp:
        work = Path(tmp)
        copy_verified(args.physics_source, work, PHYSICS)
        copy_verified(args.sdk, work, SDK)
        subprocess.run(["git", "apply", "--check", str(HERE / "contact.patch")], cwd=work, check=True)
        subprocess.run(["git", "apply", str(HERE / "contact.patch")], cwd=work, check=True)
        if sha(work / "src/phys.c") != PATCHED_C:
            raise SystemExit("補正後のソースが一致しません")
        os_name = platform.system()
        flags = {
            "Darwin": ["-D_DARWIN_C_SOURCE", "-dynamiclib", "-Wl,-install_name,@rpath/physics_lab.hjp"],
            "Linux": ["-D_DEFAULT_SOURCE", "-shared", "-fPIC"],
            "Windows": ["-D_GNU_SOURCE", "-D_USE_MATH_DEFINES", "-shared"],
        }
        if os_name not in flags:
            raise SystemExit(f"このOS用のビルド手順はありません: {os_name}")
        subprocess.run(
            [args.cc, "-std=c11", "-O2", *flags[os_name], "-Iinclude",
             "src/phys.c", "src/plugin.c", "-lm", "-o", "physics_lab.hjp"],
            cwd=work, check=True,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(work / "physics_lab.hjp", args.output)
    machine = platform.machine().lower()
    if os_name == "Darwin" and machine in {"arm64", "aarch64"}:
        target = "macos-arm64"
    elif os_name in {"Linux", "Windows"} and machine in {"x86_64", "amd64"}:
        target = "linux-x64" if os_name == "Linux" else "windows-x64"
    else:
        target = f"{os_name.lower()}-{machine}"
    args.output.with_suffix(".json").write_text(
        json.dumps({"platform": target, "sha256": sha(args.output)}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"作成: {args.output} ({os_name}/{platform.machine()})")
    print(f"SHA-256: {sha(args.output)}")


if __name__ == "__main__":
    main()
