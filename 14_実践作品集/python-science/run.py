#!/usr/bin/env python3
"""振り子実験室の実行入口。

このファイルは入力検査、実行準備、成果物の保存を担当する。
モデルの科学計算は pendulum.jp → lab_model.py（埋め込みCPython）で行う。
"""

import argparse
import csv
from decimal import Decimal, DecimalException
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import NamedTuple

sys.dont_write_bytecode = True
from chart import render_svg
from report import render_html
from runtime import PINS, find_artifacts, sha256

HERE = Path(__file__).resolve().parent
SAMPLE_CSV = HERE / "examples" / "pendulum.csv"
SOURCE_FILES = (
    "pendulum.jp", "lab_model.py", "run.py", "runtime.py", "chart.py",
    "report.py", "report_template.html", "report_style.css",
)
HEADERS = ["length_cm", "trial", "cycles", "elapsed_s", "split"]
UNIT_TO_M = {
    "length_cm": Decimal("0.01"),
    "length_m": Decimal("1"),
    "length_mm": Decimal("0.001"),
}
MODEL_KEYS = ("free", "origin", "reference", "mean")
SPLITS = ("train", "test")
MAX_FILE_BYTES = 512 * 1024
MAX_TRIALS = 1000


class Trial(NamedTuple):
    """単位を統一した測定の1行。JSON化すると、はじむが読む5要素の配列になる。"""

    length_m: float
    trial: int
    cycles: int
    elapsed_s: float
    split: str


# ----------------------------------------------------------------------
# 1. 入力を検査して内部形式に変換する
# ----------------------------------------------------------------------

def parse_row(row, unit):
    """CSVの文字列を型に変換し、想定範囲を満たす測定行だけを返す。"""
    if None in row or any(value is None for value in row.values()):
        raise ValueError("列数が見出しと一致しません")

    try:
        # 10進の単位換算後にfloat化する。0.3 mと30 cmを同じ長さ群にするため。
        meters = float(Decimal(row[unit]) * UNIT_TO_M[unit])
    except (DecimalException, OverflowError):
        raise ValueError("長さを数値で入力してください") from None
    seconds = float(row["elapsed_s"])
    cycles = int(row["cycles"])
    trial = int(row["trial"])
    split = row["split"].strip()

    # この教材の実験として扱う範囲。NaNや無限大もこの検査で拒否される。
    if not (0.001 <= meters <= 10 and 0.001 <= seconds <= 86400):
        raise ValueError("長さは0.001～10 m（0.1～1000 cm）、測定時間は0.001～86400秒です")
    if not (1 <= cycles <= 1000 and 1 <= trial <= 10000 and split in SPLITS):
        raise ValueError("cyclesは1～1000、trialは1～10000、splitはtrain/testです")
    return Trial(meters, trial, cycles, seconds, split)


def validate_split(lengths):
    """未知の長さを評価するため、同じ長さの試行を分割の両側に置かない。"""
    train, test = lengths["train"], lengths["test"]
    if train & test:
        raise ValueError("同じ長さがtrainとtestの両方にあります。長さ単位で分けてください。")
    if len(train) < 3 or len(test) < 2:
        raise ValueError("訓練は3種類以上、評価は2種類以上の異なる長さが必要です。")
    if min(test) < min(train) or max(test) > max(train):
        raise ValueError("評価用の長さは訓練範囲内に置いてください。この教材は外挿を扱いません。")


def read_trials(path):
    """単位をm/sにそろえた行・入力ハッシュ・元の長さ列名を返す。"""
    if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("512 KiB以内のCSVファイルを選んでください。")
    raw = path.read_bytes()
    reader = csv.DictReader(
        io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
    )
    headers = reader.fieldnames or []
    if len(headers) != 5 or headers[0] not in UNIT_TO_M or headers[1:] != HEADERS[1:]:
        raise ValueError(
            "見出しは length_cm（または length_m / length_mm）,trial,"
            "cycles,elapsed_s,split の順にしてください。"
        )

    unit = headers[0]
    rows = []
    seen = set()
    lengths = {side: set() for side in SPLITS}
    for line_number, row in enumerate(reader, 2):
        try:
            if len(rows) >= MAX_TRIALS:
                raise ValueError("行数は1000までです")
            record = parse_row(row, unit)
            key = (record.length_m, record.trial)
            if key in seen:
                raise ValueError("同じ長さと試行番号が重複しています")
        except (TypeError, ValueError) as exc:
            # CSVのどの行を直せばよいか分かるよう、行番号を付ける。
            raise ValueError(f"CSV {line_number}行目: {exc}") from exc

        seen.add(key)
        lengths[record.split].add(record.length_m)
        rows.append(record)

    validate_split(lengths)
    return rows, hashlib.sha256(raw).hexdigest(), unit


def get_resolution(rows, length_mm, time_s):
    """任意の計器目盛。入力しない場合は空配列で渡す（仮の値を作らない）。"""
    if length_mm is None and time_s is None:
        return []
    if length_mm is None or time_s is None:
        raise ValueError("長さと時間の最小目盛は両方指定してください。")
    if not (
        0 < length_mm <= min(row.length_m for row in rows) * 1000
        and 0 < time_s <= min(row.elapsed_s for row in rows)
    ):
        raise ValueError("最小目盛は有限な正数かつ各測定値以下にしてください。")
    return [length_mm, time_s]


# ----------------------------------------------------------------------
# 2. 実際のはじむ＋Python連携で解析する
# ----------------------------------------------------------------------

def calculate(rows, workspace, runtime, plugin, draws, seed, resolution):
    """一時領域でのみネイティブプラグインを実行し、終了結果のJSONを返す。"""
    shutil.copyfile(plugin, workspace / "hajimu_python.hjp")
    shutil.copyfile(HERE / "pendulum.jp", workspace / "pendulum.jp")
    shutil.copyfile(HERE / "lab_model.py", workspace / "lab_model.py")
    experiment = {
        "rows": rows,
        "draws": draws,
        "seed": seed,
        "resolution": resolution,
    }
    (workspace / "experiment.json").write_text(
        json.dumps(experiment, allow_nan=False), encoding="utf-8"
    )

    # 利用者のPYTHONPATHやユーザーsiteパッケージを引き継がず、添付した
    # 信頼済みの科学モジュールと標準ライブラリに限る。OSのサンドボックスではない。
    environment = dict(os.environ)
    environment.update(
        PYTHONPATH=str(workspace),
        PYTHONNOUSERSITE="1",
        PYTHONSAFEPATH="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    process = subprocess.run(
        [str(runtime), "pendulum.jp"],
        cwd=workspace,
        env=environment,
        text=True,
        errors="replace",
        capture_output=True,
        timeout=90,
    )
    result_file = workspace / "fit.json"
    if process.returncode != 0 or not result_file.is_file():
        diagnostic = (process.stdout + process.stderr).strip()[:1500]
        raise ValueError("はじむの計算が完了しませんでした。\n" + diagnostic)

    result = json.loads(result_file.read_text(encoding="utf-8"))
    predictions = result.pop("predictions")
    if len(predictions) != sum(row.split == "test" for row in rows):
        raise ValueError("予測件数が評価データ件数と一致しません。")

    # 解析結果の全試行が元の測定行に1対1で対応していることを確認する。
    expected = {(row.length_m, row.trial, row.split) for row in rows}
    actual = [
        (row["length_m"], row["trial"], row["split"])
        for row in result["observations"]
    ]
    if len(actual) != len(expected) or set(actual) != expected:
        raise ValueError("解析結果と入力の測定行が一致しません。")
    json.dumps(result, allow_nan=False)
    return result, predictions


def add_provenance(result, rows, input_hash, input_unit, runtime, version,
                   plugin_version, plugin_digest):
    """他の環境で同じ計算を再現するための情報。利用者の入力パスは含めない。"""
    train = [row for row in rows if row.split == "train"]
    test = [row for row in rows if row.split == "test"]
    result.update(
        n_train=len(train),
        n_test=len(test),
        train_lengths_cm=sorted({row.length_m * 100 for row in train}),
        test_lengths_cm=sorted({row.length_m * 100 for row in test}),
        input_sha256=input_hash,
        input_unit=input_unit,
        data_kind=(
            "synthetic_example"
            if input_hash == sha256(SAMPLE_CSV)
            else "user_supplied_unverified"
        ),
        hajimu_version=version,
        hajimu_sha256=sha256(runtime),
        python_plugin_version=plugin_version,
        plugin_sha256=plugin_digest,
        scientific_code_sha256={
            name: sha256(HERE / name) for name in SOURCE_FILES
        },
        schema_version=2,
    )


# ----------------------------------------------------------------------
# 3. 計算結果を保存する
# ----------------------------------------------------------------------

def write_csv(path, headers, rows):
    """Excel等でも読み込めるよう、CSVの引用符や改行は標準ライブラリに任せる。"""
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(headers)
        writer.writerows(rows)


def write_template(path):
    """学習者が実測値をあとから記入するための空欄付きCSVを作る。"""
    path = path.expanduser().absolute()
    if path.exists() or path.is_symlink():
        raise ValueError("テンプレート出力先が既にあります。")
    # xモードで既存ファイルを上書きしない。測定前に長さ分割を固定しておく。
    with path.open("x", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(HEADERS)
        for length in range(20, 101, 10):
            side = "test" if length in (40, 70) else "train"
            for trial in range(1, 4):
                writer.writerow([length, trial, 10, "", side])
    print(f"測定用テンプレート: {path}（elapsed_sの空欄を実測値で埋めてください）")


def save_predictions(stage, observations, predictions):
    """旧版で利用していた評価試行のCSVも出力形式を維持する。"""
    test = [row for row in observations if row["split"] == "test"]
    write_csv(
        stage / "predictions.csv",
        ["length_cm", "trial", "measured_s", "predicted_s", "residual_s"],
        (
            [row["length_m"] * 100, row["trial"], row["period_s"],
             prediction, row["residual_s"]]
            for row, prediction in zip(test, predictions)
        ),
    )


def save_measurements(stage, trials, observations):
    """元の測定全件を結果と結合する。確認候補も削除しない。"""
    raw_by_key = {
        (row.length_m, row.trial, row.split): row for row in trials
    }
    headers = [
        "length_m", "trial", "cycles", "elapsed_s", "split", "period_s",
        *[key + "_predicted_s" for key in MODEL_KEYS],
        "residual_s", "review_required",
    ]
    csv_rows = []
    for row in observations:
        key = (row["length_m"], row["trial"], row["split"])
        original = raw_by_key[key]
        csv_rows.append([
            *original,
            row["period_s"],
            *[row["predictions_s"][name] for name in MODEL_KEYS],
            row["residual_s"], int(row["review"]),
        ])
    write_csv(stage / "measurements.csv", headers, csv_rows)


def save_group_statistics(stage, groups):
    columns = (
        "length_m", "n", "mean_s", "mean_square_s2",
        "sd_s", "se_s", "min_s", "max_s",
    )
    write_csv(
        stage / "groups.csv",
        ["split", *columns],
        (
            [side, *[group[key] for key in columns]]
            for side, side_groups in groups.items() for group in side_groups
        ),
    )


def save_model_comparison(stage, models):
    scores = ("mae_s", "rmse_s", "bias_s", "group_mae_s", "group_rmse_s")
    parameters = ("slope_s2_per_m", "intercept_s2", "gravity_m_s2")
    write_csv(
        stage / "model_comparison.csv",
        ["model", "split", *parameters, *scores],
        (
            [name, side, *[model.get(key) for key in parameters],
             *[model[side][key] for key in scores]]
            for name, model in models.items() for side in SPLITS
        ),
    )


def save_results(stage, rows, result, predictions):
    """解析結果を一度だけ保存し、同じJSONからHTMLと図を描く。"""
    save_predictions(stage, result["observations"], predictions)
    save_measurements(stage, rows, result["observations"])
    save_group_statistics(stage, result["groups"])
    save_model_comparison(stage, result["models"])

    if result["instrument_resolution"]:
        columns = (
            "length_m", "trial", "split", "u_length_m", "u_period_s",
            "single_trial_g_m_s2", "u_single_trial_g_m_s2", "large_relative_uncertainty",
        )
        write_csv(
            stage / "resolution.csv", columns,
            (
                [row[key] for key in columns]
                for row in result["instrument_resolution"]["records"]
            ),
        )

    # 数値を丸めるのはHTML・SVGの表示だけ。保存JSONは計算時の精度を維持する。
    (stage / "metrics.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    svg = render_svg(result)
    (stage / "chart.svg").write_text(svg, encoding="utf-8")
    (stage / "report.html").write_text(render_html(result, svg), encoding="utf-8")


# ----------------------------------------------------------------------
# 4. コマンドラインの入口
# ----------------------------------------------------------------------

def parse_arguments():
    parser = argparse.ArgumentParser(
        description="振り子実験室: 反復計測から物理モデルを比較し、未知の長さで検証する"
    )
    parser.add_argument("csv", nargs="?", type=Path)
    parser.add_argument("--out", type=Path, help="これから作る結果フォルダー（上書き不可）")
    parser.add_argument("--template", type=Path, help="空欄付き測定テンプレートCSVの生成先")
    parser.add_argument("--plugin-version", choices=PINS, default="0.3.1")
    parser.add_argument("--bootstrap", type=int, default=1000,
                        help="訓練長さ群の再標本化回数（200〜5000）")
    parser.add_argument("--seed", type=int, default=20261226,
                        help="再標本化の乱数シード（0〜2^31-1）")
    parser.add_argument("--length-resolution-mm", type=float,
                        help="長さ測定器の最小目盛（mm）")
    parser.add_argument("--time-resolution-s", type=float,
                        help="総計測時間の表示最小目盛（秒）")
    args = parser.parse_args()

    if args.template:
        if args.csv or args.out:
            parser.error("--template と csv / --out は同時に使えません。")
    else:
        if args.out is None:
            parser.error("--out を指定してください。")
        if not 200 <= args.bootstrap <= 5000 or not 0 <= args.seed <= 2147483647:
            parser.error("--bootstrap は200〜5000、--seed は0〜2147483647を指定してください。")
    return args


def main():
    args = parse_arguments()
    if args.template:
        write_template(args.template)
        return

    out = args.out.expanduser().absolute()
    if out.exists() or out.is_symlink():
        raise ValueError("出力先が既にあります。新しいフォルダー名にしてください。")
    if not out.parent.is_dir():
        raise ValueError("--out の親フォルダーを先に作成してください。")

    source = args.csv or SAMPLE_CSV
    rows, input_hash, input_unit = read_trials(source)
    resolution = get_resolution(rows, args.length_resolution_mm, args.time_resolution_s)
    runtime, plugin, digest, version = find_artifacts(args.plugin_version)

    # 入力や計算に誤りがあった場合、既存結果はもちろん新しい結果も残さない。
    # 全て成功してから最終フォルダーへコピーする。一時ファイルは自動削除。
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".pendulum-") as temp:
        work = Path(temp)
        result, predictions = calculate(
            rows, work, runtime, plugin, args.bootstrap, args.seed, resolution
        )
        add_provenance(
            result, rows, input_hash, input_unit, runtime, version,
            args.plugin_version, digest,
        )
        stage = work / "completed"
        stage.mkdir()
        save_results(stage, rows, result, predictions)
        shutil.copytree(stage, out)

    print(
        f"訓練 {result['n_train']}件・評価 {result['n_test']}件 | "
        f"推定 g = {result['gravity_m_s2']:.4f} m/s²"
    )
    print(
        f"平均絶対誤差: 回帰 {result['mae_s']:.5f} 秒 / "
        f"訓練平均による予測 {result['baseline_mae_s']:.5f} 秒"
    )
    print(f"要確認測定: {sum(result['review_count'].values())}件（除外せず解析）")
    print(f"実験レポート: {out / 'report.html'}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, csv.Error, subprocess.TimeoutExpired) as err:
        print(f"エラー: {err}", file=sys.stderr)
        sys.exit(2)
