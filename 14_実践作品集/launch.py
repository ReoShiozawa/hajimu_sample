#!/usr/bin/env python3
"""作品選択と起動だけを担当する共通ランチャー。

各作品のデータ検証・計算・保存は個別の run.py / launcher.py が担当する。
実行入口を分けると、GUIやCLIから同じ業務処理を再利用できる。
"""
from __future__ import annotations

import argparse
from datetime import datetime
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import uuid

# 実行時のカレントディレクトリではなく、このファイルの場所を基準にする。
# 別の場所から実行しても相対パスが壊れない。
ROOT = Path(__file__).resolve().parent
PROJECTS = {"sales": "data-analysis", "science": "python-science"}
DEFAULT_DEST = Path.home() / "Documents" / "はじむ実践作品・出力"


def output_path(base: Path, project: str) -> Path:
    """既存結果を壊さないよう、実行ごとに未使用の出力先を選ぶ。"""
    base = base.expanduser().resolve()
    base.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    # 秒単位の日時だけでは同時実行時に衝突するため、乱数の識別子を加える。
    # 個別作品側が出力先の既存チェックと作成を担当する。
    return base / f"{project}-{stamp}-{uuid.uuid4().hex[:8]}"


def reveal(path: Path) -> None:
    """OSの標準機能に成果物を渡す。シェルを介さず、引数を分離する。"""
    if sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=True)
    elif sys.platform == "win32":
        os.startfile(str(path))
    elif shutil.which("xdg-open"):
        subprocess.run(["xdg-open", str(path)], check=True)
    else:
        print(path)


def run_report(
    project: str,
    csv_file: Path | None,
    dest: Path,
    show: bool,
    budget: Path | None = None,
    length_resolution: str | None = None,
    time_resolution: str | None = None,
) -> int:
    """採算帳と実験室の共通起動経路。

    子プロセスが正常終了してから成果物を開く。失敗した結果を成功扱いせず、
    子プロセスの終了コードを呼び出し元に伝える。
    """
    app = ROOT / PROJECTS[project]
    result = output_path(dest, project)

    # sys.executable により、ランチャーと同じPythonを使う。
    # 引数をリストにすることで、日本語・空白を含むパスも1個の引数として渡せる。
    command = [sys.executable, str(app / "run.py")]
    if csv_file is not None:
        command.append(str(csv_file.expanduser().resolve()))
    if budget is not None:
        if project != "sales":
            raise ValueError("予算は採算帳でのみ指定できます。")
        command += ["--budget", str(budget.expanduser().resolve())]
    if project == "science":
        if length_resolution is not None:
            command += ["--length-resolution-mm", length_resolution]
        if time_resolution is not None:
            command += ["--time-resolution-s", time_resolution]
    command += ["--out", str(result)]

    # 外部処理は個別作品の責務。ここで会計や実験の計算を二重実装しない。
    run = subprocess.run(command, cwd=app)
    if run.returncode:
        return run.returncode
    if not result.is_dir():
        raise RuntimeError("成果物フォルダーが作成されませんでした。")

    print(f"保存先: {result}")
    if show:
        # HTMLがあれば直接開く。見つからない場合は成果物一覧を見せる。
        report = next(
            (result / name for name in ("report.html", "index.html", "dashboard.html")
             if (result / name).is_file()),
            result,
        )
        reveal(report)
    return 0


def run_inventory(db: Path | None, demo: bool) -> int:
    """棚番の単体ランチャーに引数を渡す（DBに直接触れない）。"""
    app = ROOT / "desktop-inventory"
    command = [sys.executable, str(app / "tools" / "launcher.py")]
    if db:
        command += ["--db", str(db.expanduser().resolve())]
    if demo:
        command.append("--demo")
    return subprocess.run(command, cwd=app).returncode


def run_atelier(scene: int, setup: bool, frames: int) -> int:
    """工房はレポートを保存せず、ウィンドウ内で完結する。設定時だけ通信する。"""
    app = ROOT / "kinetic-atelier"
    command = [sys.executable, str(app / "run.py")]
    if setup:
        command.append("--setup")
    else:
        command.extend(["--scene", str(scene), "--frames", str(frames)])
    return subprocess.run(command, cwd=app).returncode


def doctor() -> int:
    """環境情報を表示するだけ。設定変更や依存のダウンロードは行わない。"""
    print(f"Python: {platform.python_version()} / {sys.executable}")
    print(f"OS: {platform.system()} {platform.machine()}")
    print("はじむ（PATH）:", shutil.which("hajimu") or shutil.which("nihongo") or "見つかりません")
    print("HAJIMU_BIN:", os.environ.get("HAJIMU_BIN", "未指定（PATHを参照）"))
    print("HAJIMU_REGISTRY_DIR:", os.environ.get("HAJIMU_REGISTRY_DIR", "未指定"))
    print("各作品の実行前に、対応バージョンとプラグインのSHA-256を確認します。")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """各作品が受け取れる引数を定義する。解析と実行を分けてテストしやすくする。"""
    parser = argparse.ArgumentParser(description="はじむ実践作品集：4つの作品から選んで起動")
    sub = parser.add_subparsers(dest="project", required=True)

    for key, label in (("sales", "文化祭の採算帳"), ("science", "振り子実験室")):
        cmd = sub.add_parser(key, help=label)
        cmd.add_argument("--csv", type=Path, help="入力CSV。省略時は架空のサンプルデータ")
        cmd.add_argument("--dest", type=Path, default=DEFAULT_DEST,
                         help="成果物を置く親フォルダー（上書きしない）")
        cmd.add_argument("--open", action="store_true", help="生成した成果物を開く")
        if key == "sales":
            cmd.add_argument("--budget", type=Path, help="店舗別の固定費・売上目標・利益目標CSV")
        else:
            cmd.add_argument("--length-resolution-mm", help="長さ測定器の最小目盛（mm）")
            cmd.add_argument("--time-resolution-s", help="総計測時間の表示最小目盛（秒）")

    desktop = sub.add_parser("inventory", help="棚番")
    desktop.add_argument("--demo", action="store_true", help="Pro版専用の練習データ")
    desktop.add_argument("--db", type=Path, help="保存先データベース")
    atelier = sub.add_parser("atelier", help="はじむ物理工房（ネイティブ3D）")
    atelier.add_argument("--scene", type=int, choices=range(1, 5), default=1,
                         help="実験台：1=マーブル、2=ドミノ、3=振り子、4=自由工作台")
    atelier.add_argument("--setup", action="store_true",
                         help="公式パッケージを作品内に準備（初回のみ通信、ウィンドウは開かない）")
    atelier.add_argument("--frames", type=int, default=0,
                         help="指定フレーム数で終了する動作確認用。普段は省略")
    sub.add_parser("doctor", help="環境の概要を表示（設定変更なし）")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.project == "doctor":
        return doctor()
    if args.project == "atelier":
        return run_atelier(args.scene, args.setup, args.frames)
    if args.project == "inventory":
        return run_inventory(args.db, args.demo)
    # 作品専用の引数だけが違うので、他作品にない属性はNoneにする。
    return run_report(
        args.project, args.csv, args.dest, args.open,
        budget=getattr(args, "budget", None),
        length_resolution=getattr(args, "length_resolution_mm", None),
        time_resolution=getattr(args, "time_resolution_s", None),
    )


if __name__ == "__main__":
    # CLIで読める短いエラーを表示し、OSに失敗を知らせる。
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        print(f"実行できませんでした: {exc}", file=sys.stderr)
        sys.exit(1)
