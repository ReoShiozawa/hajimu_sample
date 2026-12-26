"""SVGベクター描画。解析済みの数値を使い、ここで回帰は行わない。

SVGは図形や文字をXMLとして記述する画像形式。軸の座標変換と図形を関数に
分けておくと、グラフの寸法や色を変更しても解析そのものには影響しない。
"""

from html import escape
import math

MODEL_NAMES = {
    "free": "切片自由",
    "origin": "原点拘束",
    "reference": "標準重力",
    "mean": "訓練平均",
}
MODEL_LINES = {
    "free": ("#143d58", ""),
    "origin": ("#156e67", "9 4"),
    "reference": ("#71717a", "3 4"),
    "mean": ("#a07c45", "2 6"),
}
INK, GRID, MUTED = "#243746", "#e2e7ea", "#536675"
TRAIN, TEST, REVIEW = "#24678e", "#bc632d", "#93334b"
LEFT, RIGHT = 98, 858


def fmt(number, digits=4):
    """画面だけで数値を丸め、未算出のNoneはダッシュで表示する。"""
    return "–" if number is None else f"{number:.{digits}g}"


def text(x, y, label, size=14, fill=INK, anchor="start", weight="normal"):
    # 外から入る文字はXML用にエスケープする。
    return (
        f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" fill="{fill}" '
        f'text-anchor="{anchor}" font-weight="{weight}">'
        f'{escape(str(label))}</text>'
    )


def line(x, y, x2, y2, color=GRID, width=1, dash=""):
    return (
        f'<line x1="{x:.2f}" y1="{y:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
        f'stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash}"/>'
    )


def scale(lo, hi, start, end):
    """物理量の範囲[lo, hi]をSVGの座標[start, end]に線形変換する。

    SVGのy座標は画面下向きが正なので、上向きの軸にはstart > endを渡す。
    """
    return lambda value: start + (value - lo) / (hi - lo) * (end - start)


def model_period(model, length):
    """表示曲線のために確定済みモデルへ長さを代入する。係数は変更しない。"""
    if model["kind"] == "mean":
        return model["mean_period_s"]
    square = model["slope_s2_per_m"] * length + model["intercept_s2"]
    return math.sqrt(max(0.0, square))


def marker(x, y, split, radius=4, flag=False, title=""):
    """色だけに頼らず訓練は円・評価は四角、確認候補は外円で表す。"""
    color = TRAIN if split == "train" else TEST
    if split == "train":
        element = (
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius}" '
            f'fill="{color}" fill-opacity=".78"/>'
        )
    else:
        element = (
            f'<rect x="{x-radius:.2f}" y="{y-radius:.2f}" '
            f'width="{2*radius}" height="{2*radius}" fill="white" '
            f'stroke="{color}" stroke-width="1.7"/>'
        )
    if flag:
        element += (
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius+3}" '
            f'fill="none" stroke="{REVIEW}" stroke-width="1.6"/>'
        )
    return "<g><title>" + escape(title) + "</title>" + element + "</g>"


def nice_max(value):
    """軸上端を読みやすい1, 2, 2.5, 5, 10系列に丸める。"""
    value = max(value, 1e-12)
    power = 10**math.floor(math.log10(value))
    return next(step * power for step in (1, 2, 2.5, 5, 10) if step * power >= value)


def axes(top, bottom, low_y, high_y, x_limit, title, y_axis):
    """一つのパネルの軸・目盛・グリッドを生成する。"""
    x = scale(0, x_limit, LEFT, RIGHT)
    y = scale(low_y, high_y, bottom, top)
    parts = [
        text(36, top - 22, title, 16, weight="bold"),
        text(95, top - 6, y_axis, 11, MUTED),
    ]
    for j in range(5):
        value = low_y + (high_y - low_y) * j / 4
        yy = y(value)
        parts.extend([
            line(LEFT, yy, RIGHT, yy, GRID),
            text(87, yy + 4, fmt(value, 3), 12, MUTED, "end"),
        ])
    for j in range(6):
        value = x_limit * j / 5
        xx = x(value)
        parts.extend([
            line(xx, top, xx, bottom, GRID),
            text(xx, bottom + 17, fmt(value, 3), 12, MUTED, "middle"),
        ])
    parts.extend([
        line(LEFT, top, LEFT, bottom, INK),
        line(LEFT, bottom, RIGHT, bottom, INK),
        text(RIGHT, bottom + 33, "支点から重心までの長さ L（m）", 12, MUTED, "end"),
    ])
    return parts, x, y


def model_curves(models, x, y, low_length, high_length, squared):
    """実際に観測した長さの範囲内だけで、予測曲線を描画する。"""
    parts = []
    for name, model in models.items():
        points = []
        for index in range(101):
            length = low_length + (high_length - low_length) * index / 100
            value = model_period(model, length)
            if squared:
                value = value**2
            points.append(f"{x(length):.2f},{y(value):.2f}")
        color, dash = MODEL_LINES[name]
        coordinates = " ".join(points)
        parts.append(
            f'<polyline points="{coordinates}" fill="none" stroke="{color}" '
            f'stroke-width="2.1" stroke-dasharray="{dash}"/>'
        )
    return parts


def sd_bars(groups, x, y):
    """群平均±標本SDの縦棒。不確かさの区間と混同しない。"""
    parts = []
    for side, group in groups:
        if group["sd_s"] is None:
            continue
        xx = x(group["length_m"]) + 6
        lower = y(max(0, group["mean_s"] - group["sd_s"]))
        upper = y(group["mean_s"] + group["sd_s"])
        color = TRAIN if side == "train" else TEST
        parts.extend([
            line(xx, lower, xx, upper, color, 1.2),
            line(xx - 4, lower, xx + 4, lower, color),
            line(xx - 4, upper, xx + 4, upper, color),
        ])
    return parts


def measured_points(observations, x, y, squared):
    parts = []
    for row in observations:
        value = row["period_s"]**(2 if squared else 1)
        title = (
            f"L={row['length_m']:.5g} m ／試行 {row['trial']} ／ "
            f"T={row['period_s']:.7g} s"
        )
        parts.append(marker(
            x(row["length_m"]), y(value), row["split"],
            3.1, row["review"], title,
        ))
    return parts


def residual_panel(observations, rule, x, y):
    """訓練で決めた確認基準の範囲と、訓練／評価の残差を表示する。"""
    lower = y(rule["center_s"] - rule["threshold_s"])
    upper = y(rule["center_s"] + rule["threshold_s"])
    parts = [
        f'<rect x="{LEFT}" y="{min(lower,upper):.2f}" width="{RIGHT-LEFT}" '
        f'height="{abs(lower-upper):.2f}" fill="#eef2ed" opacity=".8"/>',
        line(LEFT, y(0), RIGHT, y(0), MUTED, 1.4, "4 3"),
        line(LEFT, lower, RIGHT, lower, "#8d9b8d", 0.8, "2 4"),
        line(LEFT, upper, RIGHT, upper, "#8d9b8d", 0.8, "2 4"),
    ]
    for row in observations:
        title = (
            f"L={row['length_m']:.5g} m ／試行 {row['trial']} ／"
            f"残差={row['residual_s']:.7g} s"
        )
        parts.append(marker(
            x(row["length_m"]), y(row["residual_s"]),
            row["split"], 3.4, row["review"], title,
        ))
    return parts


def legend():
    # 段組みの位置を固定して日本語ラベルを重ねない。
    parts = []
    for name, xx in (("free", 98), ("origin", 265), ("reference", 435), ("mean", 615)):
        color, dash = MODEL_LINES[name]
        parts.extend([
            line(xx, 888, xx + 28, 888, color, 2, dash),
            text(xx + 35, 892, MODEL_NAMES[name], 13),
        ])
    parts.extend([
        marker(102, 916, "train"), text(115, 920, "訓練", 13),
        marker(220, 916, "test"), text(233, 920, "評価", 13),
        marker(350, 916, "train", flag=True), text(363, 920, "要確認（保持）", 13),
        text(534, 920, "Aの縦棒：群平均 ± 標本SD", 13),
        text(
            36, 945,
            "Cの薄色範囲：訓練残差の中央値 ± max(0.001 s, 3.5 × 1.4826 × MAD)。"
            "同一点が重なる場合あり。",
            11, MUTED,
        ),
    ])
    return parts


def render_svg(metrics):
    """周期、周期²、残差の3パネルを、一つのSVGとして返す。"""
    observations = metrics["observations"]
    groups = [
        (side, group)
        for side, side_groups in metrics["groups"].items()
        for group in side_groups
    ]
    models = metrics["models"]
    rule = metrics["review_rule"]

    low_length = min(row["length_m"] for row in observations)
    high_length = max(row["length_m"] for row in observations)
    x_limit = nice_max(high_length * 1.03)
    endpoint_periods = [
        model_period(model, length)
        for model in models.values() for length in (low_length, high_length)
    ]
    observed_periods = [row["period_s"] for row in observations]

    # 全測定、曲線、誤差棒が図の領域内に収まる範囲を求める。
    y_limit = nice_max(max(
        observed_periods
        + [group["mean_s"] + (group["sd_s"] or 0.0) for _, group in groups]
        + endpoint_periods
    ) * 1.06)
    square_limit = nice_max(max(
        [period**2 for period in observed_periods + endpoint_periods]
    ) * 1.06)
    residual_limit = nice_max(max(
        [abs(row["residual_s"]) for row in observations]
        + [abs(rule["center_s"]) + rule["threshold_s"], 0.001]
    ) * 1.08)

    data_label = (
        "合成例（実測ではない）" if metrics["data_kind"] == "synthetic_example"
        else "利用者入力（測定の真正性は未検証）"
    )
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" role="img" '
        'aria-labelledby="fig-title fig-desc" viewBox="0 0 920 960" '
        'width="920" height="960">',
        '<title id="fig-title">振り子実験：物理モデル比較と残差</title>',
        '<desc id="fig-desc">周期・周期の二乗・残差の3パネル。'
        '円は訓練、四角は評価、外円は要確認候補。外れ値を除外していない。</desc>',
        '<rect width="920" height="960" fill="white"/>',
        '<g font-family="Hiragino Sans, Yu Gothic, Noto Sans CJK JP, sans-serif">',
        text(36, 32, "振り子実験：長さの異なる群で物理回帰を検証", 22, weight="bold"),
        text(
            36, 55,
            data_label + f"　訓練 {metrics['n_train']} 試行・評価 {metrics['n_test']} 試行",
            13, MUTED,
        ),
    ]

    # A: 物理量の周期をそのまま示す。
    panel, x, y = axes(100, 330, 0, y_limit, x_limit, "A　長さと周期", "周期 T（s）")
    parts.extend(panel)
    parts.extend(model_curves(models, x, y, low_length, high_length, squared=False))
    parts.extend(sd_bars(groups, x, y))
    parts.extend(measured_points(observations, x, y, squared=False))

    # B: 周期の二乗ではモデルが一次式になる。
    panel, x, y = axes(
        398, 588, 0, square_limit, x_limit, "B　周期の二乗による線形化", "周期² T²（s²）"
    )
    parts.extend(panel)
    parts.extend(model_curves(models, x, y, low_length, high_length, squared=True))
    parts.extend(measured_points(observations, x, y, squared=True))

    # C: 正負を同じ尺度にした残差と、確認候補の基準。
    panel, x, y = axes(
        656, 838, -residual_limit, residual_limit, x_limit,
        "C　切片自由モデルの残差", "予測 − 実測（s）",
    )
    parts.extend(panel)
    parts.extend(residual_panel(observations, rule, x, y))
    parts.extend(legend())
    parts.append("</g></svg>")
    return "\n".join(parts) + "\n"
