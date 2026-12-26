#!/usr/bin/env python3
"""固定パッケージを導入した後、PDF・合成画像・仮想端末を検査する。"""
from __future__ import annotations

import argparse
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hajimu", default=os.environ.get("HAJIMU_BIN") or shutil.which("hajimu") or shutil.which("nihongo"))
    args = parser.parse_args()
    if not args.hajimu:
        parser.error("--hajimu で実行ファイルを指定してください")
    runtime = str(Path(args.hajimu).expanduser().resolve())
    if not (ROOT / "hajimu_packages").is_dir():
        parser.error("先に hajimu pkg install と hajimu pkg audit を実行してください")

    def run(script: str, cwd: Path) -> str:
        result = subprocess.run([runtime, script], cwd=cwd, check=True, capture_output=True, text=True, timeout=20)
        if result.stderr:
            raise RuntimeError(result.stderr)
        return result.stdout

    # 一時ディレクトリを使い、利用者の既存成果物には触れない。
    with tempfile.TemporaryDirectory(prefix="hajimu-package-examples-") as directory:
        work = Path(directory)
        shutil.copytree(ROOT / "hajimu_packages", work / "hajimu_packages")
        for name in ("hajimu.json", "hajimu.lock", "01_pdf_report.jp", "02_camera_test_pattern.jp"):
            shutil.copy2(ROOT / name, work / name)
        pdf_path = work / "festival-report.pdf"
        png_path = work / "camera-test.png"
        if "合計 9500円" not in run("01_pdf_report.jp", work):
            raise RuntimeError("帳票の合計表示が不一致")
        pdf = pdf_path.read_bytes()
        if not pdf.startswith(b"%PDF-") or len(pdf) < 1000:
            raise RuntimeError("PDFの署名またはサイズが不正")
        if shutil.which("pdftotext"):
            extracted = subprocess.check_output(["pdftotext", str(pdf_path), "-"], text=True)
            if "合計: 9500円" not in extracted:
                raise RuntimeError("PDF本文に売上合計がありません")
        if "保存済み" not in run("01_pdf_report.jp", work) or pdf_path.read_bytes() != pdf:
            raise RuntimeError("既存PDFが変化しました")
        if "320x320" not in run("02_camera_test_pattern.jp", work):
            raise RuntimeError("PNGの保存メッセージが不一致")
        png = png_path.read_bytes()
        if png[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", png[16:24]) != (320, 320):
            raise RuntimeError("PNGの形式または寸法が不一致")
        if "保存済み" not in run("02_camera_test_pattern.jp", work) or png_path.read_bytes() != png:
            raise RuntimeError("既存PNGが変化しました")
        print("PDF生成・合計・上書き防止 / PNG生成・寸法・上書き防止: OK")
    if os.name == "posix":
        subprocess.run([sys.executable, str(ROOT / "serial_demo.py"), "--hajimu", runtime], check=True, timeout=20)
    else:
        print("仮想端末: このOSは未対応のためスキップ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
