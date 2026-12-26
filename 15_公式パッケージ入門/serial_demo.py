#!/usr/bin/env python3
"""実機なしでシリアル通信を試す、macOS/Linux用の仮想端末。"""
from __future__ import annotations

import argparse
import os
import select
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hajimu", default=os.environ.get("HAJIMU_BIN") or shutil.which("hajimu") or shutil.which("nihongo"))
    args = parser.parse_args()
    if os.name != "posix" or not args.hajimu:
        parser.error("macOS/Linux と、はじむ実行ファイルが必要です")
    import pty

    # マスター側はPython、スレーブ側ははじむ。物理通信機器に触れない。
    master, slave = pty.openpty()
    process = None
    try:
        process = subprocess.Popen(
            [str(Path(args.hajimu).expanduser().resolve()), "03_serial_loopback.jp", os.ttyname(slave)],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        expected = bytes([0, 128, 255])
        received = bytearray()
        deadline = time.monotonic() + 5
        while len(received) < len(expected):
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([master], [], [], max(0, remaining))[0]:
                raise RuntimeError("はじむからの受信がタイムアウトしました")
            received.extend(os.read(master, len(expected) - len(received)))
        if bytes(received) != expected:
            raise RuntimeError(f"送信バイトが不一致: {list(received)}")

        # あえて2回に分けて送り返し、分割受信でも復元できることを確認する。
        os.write(master, received[:1])
        time.sleep(0.08)
        os.write(master, received[1:])
        out, err = process.communicate(timeout=6)
        print(out.decode("utf-8"), end="")
        if process.returncode or err or "一致: 真" not in out.decode("utf-8"):
            print(err.decode("utf-8", errors="replace"), file=sys.stderr)
            raise RuntimeError("往復確認に失敗しました")
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"試験失敗: {exc}", file=sys.stderr)
        return 1
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.communicate()
        os.close(slave)
        os.close(master)


if __name__ == "__main__":
    raise SystemExit(main())
