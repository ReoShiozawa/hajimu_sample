"""実際の例に境界試験を加え、一時フォルダで実行する。元の教材は書き換えない。"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SOURCE = Path(__file__).resolve().parents[1] / "03_math_functions.jp"
BOUNDARY_CASES = """
表明(素数か(-2) == 偽, "負数")
表明(素数か(0) == 偽, "ゼロ")
表明(素数か(1) == 偽, "1は素数でない")
表明(素数か(2) == 真, "2は素数")
表明(素数か(3) == 真, "3は素数")
表明(素数か(2.5) == 偽, "小数は素数でない")
表明(素数か("7") == 偽, "文字列は素数でない")
表明(素数か(49) == 偽, "平方数は素数でない")
表明(素数か(97) == 真, "97は素数")
表明(二数の最大公約数(0, 0) == 0, "ゼロ同士の規約")
表明(二数の最大公約数(0, 18) == 18, "片方がゼロ")
表明(二数の最大公約数(48, 0) == 48, "逆向き")
表明(二数の最大公約数(-48, 18) == 6, "負の整数")
表明(二数の最大公約数(18, 48) == 6, "引数逆順")

変数 例外発生 = 偽
試行:
    二数の最大公約数(2.5, 3)
捕獲 理由:
    例外発生 = 理由 == "二つの整数を指定してください"
終わり
表明(例外発生, "小数入力で例外")

例外発生 = 偽
試行:
    二数の最大公約数("2", 3)
捕獲 理由:
    例外発生 = 理由 == "二つの整数を指定してください"
終わり
表明(例外発生, "文字列入力で例外")

表示("数学の境界試験16件：合格")
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--hajimu",
        default=os.environ.get("HAJIMU_BIN") or shutil.which("hajimu") or shutil.which("nihongo"),
    )
    args = parser.parse_args()
    if not args.hajimu:
        parser.error("--hajimu で実行ファイルを指定してください")
    runtime = Path(args.hajimu).expanduser().resolve()

    with tempfile.TemporaryDirectory(prefix="hajimu-math-test-") as directory:
        script = Path(directory) / "math-boundary.jp"
        script.write_text(SOURCE.read_text(encoding="utf-8") + "\n" + BOUNDARY_CASES, encoding="utf-8")
        result = subprocess.run(
            [str(runtime), str(script)], cwd=directory, check=True, timeout=15,
            capture_output=True, encoding="utf-8",
        )
        if result.stderr or "数学の境界試験16件：合格" not in result.stdout.splitlines():
            raise RuntimeError(result.stderr or result.stdout)
        print("数学の境界試験16件：合格")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
