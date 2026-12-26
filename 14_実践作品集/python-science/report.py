"""解析されたJSONを、利用者向けのHTMLレポートに変換する。

CSV・JSONの数値はそのまま保存し、ここでは表示だけを丸める。
静的HTMLとCSSは別ファイルにし、解析のコードを知らない学習者でも
見出し、説明、レイアウトを編集できるようにする。
"""

from html import escape
from pathlib import Path
from string import Template

from chart import MODEL_NAMES, fmt

HERE = Path(__file__).resolve().parent


def table(headers, rows):
    """ユーザーの入力をHTMLとして解釈せず、必ず文字として表示する。"""
    head = "".join(f'<th scope="col">{escape(str(label))}</th>' for label in headers)
    body = []
    for row in rows:
        cells = "".join(f"<td>{escape(str(value))}</td>" for value in row)
        body.append(f"<tr>{cells}</tr>")
    return (
        '<div class="scroll"><table>'
        f'<thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody>'
        '</table></div>'
    )


def interval_label(interval):
    """未算出の区間を数値0と混同しないようにする。"""
    if interval is None:
        return "推定不能"
    return f"{fmt(interval[0], 5)} ～ {fmt(interval[1], 5)}"


def model_table(models):
    rows = []
    for key, model in models.items():
        train, test = model["train"], model["test"]
        rows.append([
            MODEL_NAMES[key],
            fmt(model.get("slope_s2_per_m"), 5),
            fmt(model.get("intercept_s2"), 5),
            fmt(model.get("gravity_m_s2"), 5),
            fmt(train["mae_s"], 5),
            fmt(test["mae_s"], 5),
            fmt(test["rmse_s"], 5),
            fmt(test["group_mae_s"], 5),
            fmt(test["group_rmse_s"], 5),
        ])
    return table([
        "モデル", "傾き a (s²/m)", "切片 b (s²)", "g (m/s²)",
        "訓練MAE (s)", "評価MAE (s)", "評価RMSE (s)", "群MAE (s)", "群RMSE (s)",
    ], rows)


def split_label(side):
    return "訓練" if side == "train" else "評価"


def group_table(groups):
    rows = []
    for side, side_groups in groups.items():
        for group in side_groups:
            rows.append([
                split_label(side), fmt(group["length_m"], 6), group["n"],
                fmt(group["mean_s"], 6), fmt(group["sd_s"], 5), fmt(group["se_s"], 5),
                fmt(group["min_s"], 6), fmt(group["max_s"], 6),
            ])
    return table([
        "分割", "L (m)", "試行数", "平均周期 (s)", "SD (s)",
        "SE (s)", "最小 (s)", "最大 (s)",
    ], rows)


def bootstrap_table(bootstrap):
    free_count = f"{bootstrap['free_valid']} / {bootstrap['draws']}"
    origin_count = f"{bootstrap['origin_valid']} / {bootstrap['draws']}"
    return table(
        ["モデルとパラメータ", "95%パーセンタイル区間", "有効再標本数"],
        [
            ["切片自由 g (m/s²)", interval_label(bootstrap["free_gravity_ci_m_s2"]), free_count],
            ["切片自由 b (s²)", interval_label(bootstrap["free_intercept_ci_s2"]), free_count],
            ["原点拘束 g (m/s²)", interval_label(bootstrap["origin_gravity_ci_m_s2"]), origin_count],
        ],
    )


def instrument_section(instrument):
    """計器目盛を記入した場合だけタイプB標準不確かさの表を出す。"""
    if instrument is None:
        return """
        <h3>測定器の最小目盛</h3>
        <p>指定なし。目盛の丸めによるタイプB標準不確かさは未算出。
        <code>--length-resolution-mm</code> と <code>--time-resolution-s</code>
        を両方指定すると個々の試行について計算できる。</p>
        """
    rows = []
    for row in instrument["records"]:
        rows.append([
            split_label(row["split"]), fmt(row["length_m"], 6), row["trial"],
            fmt(row["u_length_m"], 5), fmt(row["u_period_s"], 5),
            fmt(row["single_trial_g_m_s2"], 6), fmt(row["u_single_trial_g_m_s2"], 5),
            "近似注意" if row["large_relative_uncertainty"] else "",
        ])
    measurements = table([
        "分割", "L (m)", "試行", "u(L) (m)", "u(T) (s)",
        "g (m/s²)", "u(g) (m/s²)", "注意",
    ], rows)
    return f"""
    <h3>測定器の最小目盛から見積もるタイプB標準不確かさ</h3>
    <p>入力した長さ最小目盛は {fmt(instrument['length_resolution_mm'], 5)} mm、
    総時間最小目盛は {fmt(instrument['time_resolution_s'], 5)} s。
    丸め誤差を矩形分布（±最小目盛/2）と仮定して、u(L)=ΔL/√12、
    u(T)=Δt/(√12×往復数) とした。単独試行の g=4π²L/T² に
    独立な一次誤差伝播 u(g)=g√((u(L)/L)²+(2u(T)/T)²) を適用した。</p>
    <details>
      <summary>全試行の目盛由来の標準不確かさ</summary>
      {measurements}
    </details>
    <p class="muted">これは目盛の丸めだけに由来する推定であり、反応時間・校正偏差・
    反復測定のSD・回帰のブートストラップ区間とは別の量。測定値に対する相対標準
    不確かさが大きい場合は一次近似に注意。<a href="resolution.csv" download>CSV</a></p>
    """


def observation_tables(observations):
    """確認候補の表と、候補を含む全測定の表を用意する。"""
    headers = [
        "分割", "L (m)", "試行", "実測 (s)", "切片自由", "原点拘束",
        "標準重力", "訓練平均", "残差 (s)", "確認",
    ]
    rows = []
    flagged = []
    for row in observations:
        labelled = [
            split_label(row["split"]), fmt(row["length_m"], 6), row["trial"],
            fmt(row["period_s"], 6),
            *[fmt(row["predictions_s"][key], 6) for key in MODEL_NAMES],
            fmt(row["residual_s"], 5), "要確認" if row["review"] else "",
        ]
        rows.append(labelled)
        if row["review"]:
            flagged.append(labelled)
    review_table = (
        table(headers, flagged) if flagged else
        "<p>確認候補はない。ただし、測定値が真に正確であることを保証するわけではない。</p>"
    )
    return review_table, table(headers, rows)


def provenance_html(metrics, data_label):
    """結果の由来を表示する。利用者のファイル名や個人のパスは含めない。"""
    bootstrap = metrics["bootstrap"]
    fields = [
        ("データ", data_label),
        ("入力の長さ列", metrics["input_unit"]),
        ("入力 SHA-256", metrics["input_sha256"]),
        ("はじむ", metrics["hajimu_version"]),
        ("はじむ SHA-256", metrics["hajimu_sha256"]),
        ("埋込CPython", metrics["embedded_python_version"]),
        ("Python連携", metrics["python_plugin_version"]),
        ("プラグイン SHA-256", metrics["plugin_sha256"]),
        *[
            (name + " SHA-256", digest)
            for name, digest in metrics["scientific_code_sha256"].items()
        ],
        ("再標本化", f"{bootstrap['draws']}回 / seed={bootstrap['seed']}"),
    ]
    return "".join(
        f"<span>{escape(key)}</span><code>{escape(str(value))}</code>"
        for key, value in fields
    )


def render_html(metrics, svg):
    """テンプレートの差し込み欄を埋め、自立HTMLを作る。

    CSSとSVGは最終HTMLに埋め込むので、ブラウザーでネット接続せず表示できる。
    表のセルと再現情報はescape済み。図もchart.pyが作った安全なSVGを渡す。
    """
    template = Template((HERE / "report_template.html").read_text(encoding="utf-8"))
    css = (HERE / "report_style.css").read_text(encoding="utf-8")

    data_label = (
        "合成例・実測ではない" if metrics["data_kind"] == "synthetic_example"
        else "利用者入力・実測かどうか未検証"
    )
    bootstrap = metrics["bootstrap"]
    models = metrics["models"]
    rule = metrics["review_rule"]
    review = metrics["review_count"]
    raw_observations = metrics["observations"]
    flagged_table, all_observations = observation_tables(raw_observations)
    best = min(models, key=lambda name: models[name]["test"]["mae_s"])

    return template.substitute(
        css=css,
        data_label=escape(data_label),
        n_train=metrics["n_train"],
        n_test=metrics["n_test"],
        train_groups=len(metrics["groups"]["train"]),
        test_groups=len(metrics["groups"]["test"]),
        gravity=fmt(metrics["gravity_m_s2"], 6),
        gravity_ci=interval_label(bootstrap["free_gravity_ci_m_s2"]),
        mae=fmt(metrics["mae_s"], 5),
        baseline_mae=fmt(metrics["baseline_mae_s"], 5),
        review_count=sum(review.values()),
        train_review=review["train"],
        test_review=review["test"],
        svg=svg,
        comparison=model_table(models),
        best_name=MODEL_NAMES[best],
        group_statistics=group_table(metrics["groups"]),
        bootstrap_statistics=bootstrap_table(bootstrap),
        draws=bootstrap["draws"],
        instrument=instrument_section(metrics["instrument_resolution"]),
        center=fmt(rule["center_s"], 5),
        threshold=fmt(rule["threshold_s"], 5),
        mad=fmt(rule["mad_s"], 5),
        flagged_table=flagged_table,
        n_observations=len(raw_observations),
        all_observations=all_observations,
        provenance=provenance_html(metrics, data_label),
    )
