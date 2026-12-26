#!/usr/bin/env python3
"""教材の目次、構文、オフラインで再現できる出力を検査する（外部ライブラリ不要）。"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from collections import Counter
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tests" / "examples.json"
VERSION = "1.5.2"
TIMEOUT = 10
# はじむのソースだけを対象にする。開発者の環境に後から入れたものは教材ではない。
IGNORED = {".git", ".working", ".venv", "__pycache__", "hajimu_packages", "node_modules", "_hajimu"}
MODES = {"cli", "gui", "server", "service", "package", "module", "test"}
MARKDOWN_LINK = re.compile(r"!?\[[^\]]*\]\((<[^>]+>|[^)\s]+)(?:\s+\"[^\"]*\")?\)")


def path_key(path: Path) -> str:
    """ファイルシステムにより日本語の濁点が分離されても、同じ教材とみなす。"""
    return unicodedata.normalize("NFC", path.as_posix())


def source_files(root: Path) -> dict[str, Path]:
    paths = {}
    for chapter in sorted(root.glob("[0-9][0-9]_*")):
        if not chapter.is_dir():
            continue
        for folder, children, names in os.walk(chapter):
            children[:] = [name for name in children if name not in IGNORED and not name.startswith(".")]
            for name in names:
                if name.endswith(".jp"):
                    path = Path(folder) / name
                    paths[path_key(path.relative_to(root))] = path
    return paths


def load_cases(file: Path) -> dict[str, dict]:
    """重複IDを静かに上書きせず、未分類の新教材も検査から漏らさない。"""
    cases = {}
    for case in json.loads(file.read_text(encoding="utf-8")):
        name = case["file"]
        if name in cases or case["mode"] not in MODES:
            raise ValueError(f"重複または分類の誤り: {name}")
        if case["mode"] == "cli" and not (case.get("lines") or case.get("pattern")):
            raise ValueError(f"CLIには判定する出力行が必要です: {name}")
        if case["mode"] != "cli" and not case.get("reason"):
            raise ValueError(f"実行しない理由がありません: {name}")
        cases[name] = case
    return cases


def markdown_files(root: Path):
    for folder, children, names in os.walk(root):
        children[:] = [n for n in children if n not in IGNORED and not n.startswith(".")]
        for name in names:
            if name.endswith(".md"):
                yield Path(folder) / name


def check_guides(root: Path) -> list[str]:
    problems = []
    # 目次から全章に辿れること、リンク先の画像・サンプルが配布物に存在することを確認する。
    index = (root / "README.md").read_text(encoding="utf-8")
    for folder in sorted(p for p in root.glob("[0-9][0-9]_*") if p.is_dir()):
        if not (folder / "README.md").is_file() or path_key(Path(folder.name)) + "/" not in index:
            problems.append(f"目次または章READMEなし: {folder.name}")
    for doc in markdown_files(root):
        fence = None
        for n, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
            marker = re.match(r"^\s*(`{3,}|~{3,})", line)
            if marker:
                if fence is None:
                    fence = marker[1]
                elif marker[1].startswith(fence):
                    fence = None
                continue
            if fence is not None:
                continue
            for match in MARKDOWN_LINK.finditer(line):
                url = urlsplit(match[1].strip("<>"))
                if url.scheme or url.netloc or not url.path:
                    continue
                path = (doc.parent / unquote(url.path)).resolve()
                if not path.is_relative_to(root.resolve()) or not path.exists():
                    problems.append(f"{path_key(doc.relative_to(root))}:{n}: リンク切れ {match[1]}")
    return problems


def check_output(case: dict, output: str) -> None:
    """順序だけでなく行全体を照合。『12』を『120』に誤って一致させない。"""
    lines = output.splitlines()
    cursor = 0
    for expected in case.get("lines", []):
        try:
            cursor = lines.index(expected, cursor) + 1
        except ValueError:
            raise ValueError(f"期待する行がありません: {expected!r}") from None
    if "pattern" in case and not any(re.fullmatch(case["pattern"], line) for line in lines):
        raise ValueError(f"期待する形式の行がありません: {case['pattern']}")


def run_one(runtime: Path, file: Path, case: dict, work: Path) -> None:
    """一時フォルダーに結果を分離し、個人のパッケージ・トークン等は引き継がない。"""
    env = {"HOME": str(work), "LANG": "C.UTF-8", "PATH": os.defpath,
           "TMPDIR": str(work), "TEMP": str(work), "TMP": str(work)}
    if os.name == "nt" and "SystemRoot" in os.environ:
        env["SystemRoot"] = os.environ["SystemRoot"]

    def call(args: list[str]) -> str:
        result = subprocess.run(
            [str(runtime), *args, str(file)], cwd=work, env=env, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=TIMEOUT, encoding="utf-8", errors="strict",
        )
        if result.returncode or result.stderr.strip():
            raise ValueError(f"終了 {result.returncode}: {(result.stderr or result.stdout)[-800:]}")
        return result.stdout

    # -a は構文木を作るだけで、ネイティブパッケージや画面を開かない。
    call(["-a"])
    if case["mode"] == "cli":
        check_output(case, call([]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", default=os.environ.get("HAJIMU_BIN", "hajimu"), help="はじむ v1.5.2 の実行ファイル")
    parser.add_argument("--list", action="store_true", help="各教材を自動実行するか、その理由を表示")
    parser.add_argument("--guides-only", action="store_true", help="処理系なしで目次・リンク・全教材の分類のみ検査")
    args = parser.parse_args()
    sources = source_files(ROOT)
    cases = load_cases(MANIFEST)
    if args.list:
        for name, case in cases.items():
            print(f"{case['mode']:7} {name}  {case.get('reason', '')}")
        return 0
    problems = check_guides(ROOT)
    for name in sorted(sources.keys() ^ cases.keys()):
        problems.append(f"検査表に未登録／実ファイルなし: {name}")
    if not args.guides_only:
        found = shutil.which(args.runtime)
        if not found:
            parser.error("はじむが見つかりません。--runtime で実行ファイルを指定してください。")
        runtime = Path(found).resolve()
        version = subprocess.run([str(runtime), "--version"], capture_output=True, text=True, timeout=TIMEOUT, check=True)
        if not re.search(r"\bv" + re.escape(VERSION) + r"(?![\w.\-+])", version.stdout + version.stderr):
            parser.error(f"検証対象は v{VERSION} です。処理系の版を確認してください。")
        for name in sorted(sources.keys() & cases.keys()):
            try:
                with tempfile.TemporaryDirectory(prefix="hajimu-check-") as tmp:
                    run_one(runtime, sources[name], cases[name], Path(tmp))
            except (ValueError, OSError, subprocess.SubprocessError) as error:
                problems.append(f"{name}: {error}")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    counts = Counter(case["mode"] for case in cases.values())
    if args.guides_only:
        print(f"目次・リンク・全{len(cases)}ファイルの分類: OK")
    else:
        print(f"構文 {len(sources)}本 / CLI実行・出力 {counts['cli']}本 / 構文のみ {len(sources) - counts['cli']}本: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
