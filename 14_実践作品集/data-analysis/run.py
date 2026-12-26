#!/usr/bin/env python3
"""文化祭の採算帳のコマンドライン入口。

信頼できる実行系・拡張パッケージを準備し、入力を検証する。
会計計算は report.jp に任せ、生成結果の表示とファイル保存だけを補助する。
"""
import argparse
import csv
import hashlib
import io
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from decimal import Decimal
from xml.etree import ElementTree as ET

from dashboard import render_dashboard

BASE = pathlib.Path(__file__).resolve().parent
# clone先の場所やOSに関係なく、同じ手順で動かせるようにする。
MIN_HAJIMU_VERSION = (1, 5, 2)
INPUT_LIMIT = 512 * 1024
MAX_RECORDS = 1000
MAX_NAME_LENGTH = 80
OUTPUTS = ("report.xlsx", "trends.svg", "report.html")
SALES_COLUMNS = ("日付", "商品", "数量", "単価", "単位原価")
BUDGET_COLUMNS = ("店舗", "固定費", "目標売上", "目標利益")


def runtime():
    """PATHまたは明示したHAJIMU_BINから、必要な版の実行系を選ぶ。

    古い版のランタイムがPATHの先頭にあっても誤って実行しない。
    特定の開発者のディレクトリやビルド構成には依存しない。
    """
    explicit = os.environ.get("HAJIMU_BIN")
    choices = (
        [explicit]
        if explicit
        else [shutil.which("hajimu"), shutil.which("nihongo")]
    )
    for choice in choices:
        if not choice:
            continue
        candidate = pathlib.Path(shutil.which(str(choice)) or choice).expanduser().resolve()
        if not candidate.is_file() or not os.access(candidate, os.X_OK):
            continue
        try:
            result = subprocess.run(
                [str(candidate), "--version"], capture_output=True, timeout=8
            )
            version = result.stdout.decode("utf-8", errors="replace")
        except (OSError, subprocess.TimeoutExpired):
            continue
        match = re.search(r"v(\d+)\.(\d+)\.(\d+)", version)
        if match and tuple(map(int, match.groups())) >= MIN_HAJIMU_VERSION:
            return candidate
    raise ValueError("はじむ v1.5.2 以上を用意して HAJIMU_BIN に実行ファイルを指定してください。")


def target():
    # 同じ機能名の拡張でもOS/CPUによってネイティブバイナリは異なる。
    system = platform.system().lower()
    arch = platform.machine().lower()
    systems = {"darwin": "macos", "windows": "windows", "linux": "linux"}
    architectures = {"arm64": "arm64", "aarch64": "arm64",
                     "x86_64": "x64", "amd64": "x64"}
    key = systems.get(system, system) + "-" + architectures.get(arch, arch)
    if key not in {"macos-arm64", "linux-x64", "windows-x64"}:
        raise ValueError("配布バイナリの対象外です: " + key)
    return key


def lock():
    """配布物のバージョンとSHA-256を固定したファイルを読む。"""
    return json.loads((BASE / "plugins.lock.json").read_text(encoding="utf-8"))


def copy_plugins(stage):
    """必要パッケージ3個だけを一時領域へコピーし、同じ配布物か照合する。"""
    key = target()
    explicit = os.environ.get("HAJIMU_REGISTRY_DIR")
    # registry 直下に binaries/ がある形式と、チェック済み .hjp のフラット配置を許す。
    roots = (
        [pathlib.Path(explicit).expanduser()]
        if explicit
        else [BASE / ".plugins", pathlib.Path.home() / ".hajimu/registry"]
    )
    for name, info in lock().items():
        digest = info[key]
        files = [
            path for root in roots for path in (
                root / "binaries" / (digest + ".hjp"),
                root / (digest + ".hjp"),
                root / (name + ".hjp"),
            )
        ]
        binary = next((p for p in files if p.is_file()), None)
        if binary is None:
            raise ValueError(name + " を見つけられません。prepare.py を実行するか、"
                             "HAJIMU_REGISTRY_DIR で registry を指定してください。")
        data = binary.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(name + " のSHA-256が固定した配布版と一致しません。")
        (stage / (name + ".hjp")).write_bytes(data)


def safe_csv(source, budget=False):
    """ファイル上限・UTF-8・CSV構文と列の整合性。数値と集計ははじむで検証。"""
    label = "予算CSV" if budget else "売上CSV"
    if not source.is_file():
        raise ValueError(label + "が存在しません: " + str(source))
    # 大きすぎるファイル全体をメモリに載せない。BOMは読み込む時点で除去する。
    with source.open("rb") as file:
        raw = file.read(INPUT_LIMIT + 1)
    if len(raw) > INPUT_LIMIT:
        raise ValueError(label + "は512 KiB以下にしてください。")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError(label + "をUTF-8またはUTF-8 BOM付きで保存し直してください。") from None
    # ExcelはXML形式のため、XMLで保持できない制御文字は拒否する。
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", text):
        raise ValueError(label + "に表計算で使用できない制御文字があります。")
    # 「,」で単純にsplitすると、引用符内にカンマ/改行がある名前を壊す。
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    columns = tuple(next(reader, ()))
    valid_columns = (
        (BUDGET_COLUMNS,)
        if budget
        else (SALES_COLUMNS, SALES_COLUMNS + ("店舗",))
    )
    if columns not in valid_columns:
        raise ValueError(label + "の見出しが指定の形式ではありません。")
    count = 0
    for count, row in enumerate(reader, 1):
        if count > MAX_RECORDS:
            raise ValueError(label + "の明細は1,000件までです。")
        if len(row) != len(columns):
            raise ValueError(f"{label}の明細{count}件目の列数が不正です。")
        # 名前の列だけを共通検査。日付・金額の意味上の検証はreport.jpで行う。
        if budget:
            name_columns = (0,)
        elif len(columns) == 6:
            name_columns = (1, 5)
        else:
            name_columns = (1,)
        for i in name_columns:
            # XMLの改行正規化で CR と LF が同じ店名に見える問題を防ぐ。
            # レコードの区切りとしてのCRLFは有効。名称内の改行はLFを使用する。
            if "\r" in row[i]:
                raise ValueError(
                    f"{label}の明細{count}件目: {columns[i]}内の改行はLFを使ってください。"
                )
            if not row[i].strip() or len(row[i]) > MAX_NAME_LENGTH:
                raise ValueError(f"{label}の明細{count}件目: {columns[i]}は空白だけでない1〜80文字です。")
    if not count:
        raise ValueError(label + "に見出し以外の明細がありません。")
    return text.encode("utf-8")


def native_sheet(stage, sheet_number):
    """ExcelをZIPとして開き、指定シートの「セルの番地: 値」の辞書を得る。

    これがHTML・SVG表示で参照する原本。Pythonで会計計算を二重実装しない。
    jp_celで生成した既知のinlineStr/数値セルのため、任意のExcel読込器ではない。
    """
    with zipfile.ZipFile(stage / "report.xlsx") as book:
        xml = ET.fromstring(book.read(f"xl/worksheets/sheet{sheet_number}.xml"))
    return {cell.attrib["r"]: "".join(cell.itertext()) for cell in xml.findall(".//{*}c")}


def freeze_headers(stage):
    """OOXMLの表示設定だけを追加し、集計値や書式はjp_celの出力を保持する。"""
    path = stage / "report.xlsx"
    tmp = stage / ".display.xlsx"
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    # 既存prefixやセルを再シリアライズせず、既知構造にビューを挿入。
    view = (b'<sheetViews><sheetView showGridLines="0" workbookViewId="0">'
            b'<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
            b'<selection pane="bottomLeft" activeCell="A2" sqref="A2"/>'
            b'</sheetView></sheetViews>')
    with zipfile.ZipFile(path) as inp, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as out:
        for item in inp.infolist():
            data = inp.read(item.filename)
            if re.fullmatch(r"xl/worksheets/sheet[2-7]\.xml", item.filename):
                root = ET.fromstring(data)
                if root.tag != f"{{{ns}}}worksheet" or root.find(f"{{{ns}}}sheetViews") is not None:
                    raise ValueError("帳票の表示構造が想定と異なります。")
                if b"<cols>" not in data:
                    raise ValueError("帳票の列幅設定がありません。")
                data = data.replace(b"<cols>", view + b"<cols>", 1)
            elif item.filename == "xl/workbook.xml":
                if b"<bookViews>" not in data:
                    data = data.replace(b"<sheets>", b"<bookViews><workbookView/></bookViews><sheets>", 1)
            out.writestr(item, data)
    os.replace(tmp, path)


def label_chart(stage):
    """plotの座標・系列を保ったまま、SVGの目盛りと凡例を読みやすく調整する。

    pinned版のplotが生成するSVGの座標・テキスト形式に合わせている。
    点に付けたツールチップはネイティブ帳票の正確な円のセルを参照し、
    plotの近似表示から金額の再計算をしない。
    """
    daily = native_sheet(stage, 3)
    dates = [daily[f"A{i}"] for i in range(2, 1002) if f"A{i}" in daily]
    ns = "http://www.w3.org/2000/svg"
    ET.register_namespace("", ns)
    chart = stage / "trends.svg"
    tree = ET.parse(chart)
    svg = tree.getroot()
    svg.set("viewBox", "0 0 920 460")
    svg.set("role", "img")
    svg.set("aria-labelledby", "chart-title chart-desc")
    svg.set("font-family", "system-ui, sans-serif")
    for index, (tag, ident, message) in enumerate([
        ("title", "chart-title", "営業日別の売上・原価・粗利"),
        ("desc", "chart-desc", "記録がある営業日を等間隔に示します。単位は円。全数値はExcelの日別シートにあります。"),
    ]):
        element = ET.Element(f"{{{ns}}}{tag}", id=ident)
        element.text = message
        svg.insert(index, element)
    # 年を跨ぐと月日だけでは識別できないため、日付の表示形式を切り替える。
    full_year = len({d[:4] for d in dates}) > 1
    axis_chars = 0
    # 目盛り・タイトルの座標は固定しているplotのSVGレイアウトに対応する。
    for element in svg.iter(f"{{{ns}}}text"):
        value = element.text or ""
        if element.get("x") == "88" and value:
            formatted = format(Decimal(value), ",f")
            element.text = formatted.rstrip("0").rstrip(".") if "." in formatted else formatted
            axis_chars = max(axis_chars, len(element.text))
        elif element.get("y") == "426" and value.isdigit():
            idx = int(value) - 1
            if 0 <= idx < len(dates):
                label = dates[idx] if full_year else dates[idx][5:]
                element.text = label.replace("-", "/")
        elif element.get("y") == "28":
            element.text = "営業日別の売上・原価・粗利（円）"
        elif element.get("y") == "450":
            element.text = "売上を記録した日（記録のない日は省略）"
    # SVG点のtooltipも営業日と金額で読めるようにする。
    lines = svg.findall(f"{{{ns}}}polyline")
    # report.jpの系列順は売上・原価・粗利。日別シートのC、D、E列と対応する。
    columns = {line.get("stroke"): col for line, col in zip(lines, "CDE")}
    for line, pattern in zip(lines, ["", "7 4", "3 4"]):
        line.set("stroke-width", "2.6")
        if pattern:
            line.set("stroke-dasharray", pattern)
    # 高額な目盛りが左端で切れないように、描画領域だけ広げる。
    if axis_chars > 11:
        margin = max(0, axis_chars * 8 - 78)
        svg.set("viewBox", f"{-margin} 0 {920+margin} 460")
        svg.set("width", str(920 + margin))
    # 凡例にも同じ線種を使い、色だけではなく形でも系列を判別できるようにする。
    for element in list(svg.iter(f"{{{ns}}}text")):
        if element.get("y") != "56":
            continue
        x, color = element.get("x"), element.get("fill")
        if color not in columns or x is None:
            continue
        pattern = {"C": "", "D": "7 4", "E": "3 4"}[columns[color]]
        pos = float(x)
        element.set("x", str(pos + 36))
        key = ET.Element(f"{{{ns}}}line", {
            "x1": str(pos), "x2": str(pos + 29), "y1": "51", "y2": "51",
            "stroke": color, "stroke-width": "2.6",
        })
        if pattern:
            key.set("stroke-dasharray", pattern)
        svg.append(key)

    for point in svg.iter(f"{{{ns}}}circle"):
        title = point.find(f"{{{ns}}}title")
        if title is not None and title.text and ": " in title.text:
            ordinal = title.text.split(": ", 1)[0]
            if ordinal.isdigit() and 1 <= int(ordinal) <= len(dates):
                value = daily[columns[point.get("fill")] + str(int(ordinal) + 1)]
                title.text = dates[int(ordinal)-1] + "： " + format(Decimal(value), ",f") + " 円"
    tree.write(chart, encoding="utf-8", xml_declaration=True)


def validate_outputs(stage):
    """保存前にXLSX内部XML、SVG、HTMLの構造を最低限検査する。"""
    with zipfile.ZipFile(stage / OUTPUTS[0]) as z:
        if z.testzip() or "xl/workbook.xml" not in z.namelist():
            raise ValueError("生成したXLSXの構造を確認できません。")
        for name in z.namelist():
            if name.endswith(".xml"):
                ET.fromstring(z.read(name))
    if not (stage / OUTPUTS[2]).read_text(encoding="utf-8").startswith("<!doctype html>"):
        raise ValueError("生成したHTMLが正しくありません。")
    if not ET.parse(stage / OUTPUTS[1]).getroot().tag.endswith("}svg"):
        raise ValueError("生成したSVGが正しくありません。")


def execute_hajimu(stage, executable):
    """引数の配列で実行し、ユーザーのパスやCSV内容をシェルへ渡さない。"""
    shutil.copyfile(BASE / "report.jp", stage / "report.jp")
    process = subprocess.run(
        [str(executable), "report.jp"],
        cwd=stage, capture_output=True, timeout=90,
    )
    if process.returncode:
        reason = (process.stderr or process.stdout).decode(
            "utf-8", errors="replace"
        ).strip()
        raise ValueError(
            reason or "はじむが異常終了しました。実行時依存も確認してください。"
        )


def export_outputs(stage, destination):
    """新規出力先を予約し、成功した完成品だけをコピーする。

    mkdirとxbで既存ファイルを上書きしない。
    コピー途中の失敗時は今回作ったファイルだけ片付ける。
    """
    destination.mkdir()
    created = []
    try:
        for name in OUTPUTS:
            path = destination / name
            with path.open("xb") as output:
                created.append(path)
                with (stage / name).open("rb") as original:
                    shutil.copyfileobj(original, output)
    except BaseException:
        for path in created:
            path.unlink()
        if not any(destination.iterdir()):
            destination.rmdir()
        raise


def build(source, destination, budget=None):
    """入力検証 → はじむによる生成 → 表示調整 → チェック → 保存。"""
    if os.path.lexists(destination):
        raise ValueError("上書きはしません。まだ存在しない出力フォルダーを指定してください。")
    contents = safe_csv(source)
    if budget:
        budget_contents = safe_csv(budget, budget=True)
    else:
        # 予算未指定を表す、見出しだけの内部CSV。固定費を0円と仮定しない。
        budget_contents = (",".join(BUDGET_COLUMNS) + "\n").encode("utf-8")
    executable = runtime()
    destination.parent.mkdir(parents=True, exist_ok=True)

    # 生成処理は隔離した一時領域だけで実行する。
    # 正常終了・検証が完了するまでユーザーの出力先には結果を書かない。
    with tempfile.TemporaryDirectory(prefix=".festival-", dir=destination.parent) as work:
        stage = pathlib.Path(work)
        copy_plugins(stage)
        (stage / "input.csv").write_bytes(contents)
        (stage / "budget.csv").write_bytes(budget_contents)
        execute_hajimu(stage, executable)
        label_chart(stage)
        freeze_headers(stage)
        render_dashboard(stage, [native_sheet(stage, n) for n in range(1, 8)])
        validate_outputs(stage)
        export_outputs(stage, destination)

        summary = native_sheet(stage, 1)
        print(" / ".join(
            label + " " + format(Decimal(summary[cell]), ",f") + " 円"
            for label, cell in (("売上", "B6"), ("原価", "B7"), ("粗利", "B8"))
        ))
        print(f"保存先: {destination}")


def main():
    """コマンドライン引数から入力を選ぶ。省略時だけ架空の標準見本を使う。"""
    parser = argparse.ArgumentParser(description="文化祭の採算帳（Hajimu）")
    parser.add_argument("csv", type=pathlib.Path, nargs="?", help="売上CSV（省略時は複数店舗のサンプル）")
    parser.add_argument("--budget", type=pathlib.Path, help="店舗別の期間予算CSV")
    parser.add_argument("--out", type=pathlib.Path,
                        default=pathlib.Path("festival-" + datetime.now().strftime("%Y%m%d-%H%M%S")))
    opt = parser.parse_args()
    try:
        source = opt.csv or BASE / "examples/multi-store.csv"
        budget = opt.budget or (BASE / "examples/budget.csv" if opt.csv is None else None)
        build(
            source.expanduser(), opt.out.expanduser().absolute(),
            budget.expanduser() if budget else None,
        )
    except (OSError, ValueError, csv.Error, zipfile.BadZipFile, ET.ParseError, subprocess.TimeoutExpired) as exc:
        print("作成できませんでした:", exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
