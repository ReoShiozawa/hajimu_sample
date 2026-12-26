"""振り子実験室の科学計算。

はじむの pendulum.jp から、公式 hajimu_python プラグインを通して実際の
CPythonで呼び出す。標準ライブラリだけで解析できる。

公開する関数は calibrate（訓練のみ）と evaluate（確定済みモデルの評価）。
どちらもJSON文字列を返すため、はじむ側で受け取って保存できる。
"""

import json
import math
import platform
import random
import statistics as st

# 標準重力は比較用の固定値で、実験した土地の真の重力とは限らない。
REFERENCE_G = 9.80665
GRAVITY_FACTOR = 4 * math.pi**2
MODEL_NAMES = {
    "free": "切片自由",
    "origin": "原点拘束",
    "reference": "標準重力",
    "mean": "訓練平均",
}


def _json(value):
    """NaNや無限大は標準JSONの数値ではないので保存させない。"""
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )


# ----------------------------------------------------------------------
# 1. 反復測定を長さのグループにまとめる
# ----------------------------------------------------------------------

def summarize(rows):
    """[長さ(m), 試行番号, 周期(s)] の行を長さ別の統計量にまとめる。

    平均(T²) と 平均(T)² は一般に異なる。回帰では前者を使う。
    標本標準偏差(SD)はn-1で割り、標準誤差(SE)はSD/√nで求める。
    1試行しかない場合はSD・SEを計算せず、Noneで未算出を表す。
    """
    groups = {}
    for length, _trial, period in rows:
        groups.setdefault(length, []).append(period)

    summary = []
    for length, periods in sorted(groups.items()):
        # データの順を固定して、CSVの行順による再標本化への影響をなくす。
        periods = sorted(periods)
        n = len(periods)
        sd = st.stdev(periods) if n >= 2 else None
        summary.append({
            "length_m": length,
            "n": n,
            "mean_s": st.mean(periods),
            "mean_square_s2": st.mean(period * period for period in periods),
            "sd_s": sd,
            "se_s": sd / math.sqrt(n) if sd is not None else None,
            "min_s": min(periods),
            "max_s": max(periods),
        })
    return summary


# ----------------------------------------------------------------------
# 2. 物理モデルを推定する
# ----------------------------------------------------------------------

def origin_slope(groups):
    """原点拘束 T² = aL の最小二乗係数 a = Σ(LT²)/Σ(L²)。"""
    numerator = math.fsum(
        group["length_m"] * group["mean_square_s2"] for group in groups
    )
    denominator = math.fsum(group["length_m"]**2 for group in groups)
    return numerator / denominator


def coefficients(groups):
    """長さ群を等重みとした T² = aL + b と T² = cL の係数を求める。

    試行回数を増やした一つの長さが、係数を過剰に支配しないようにする。
    """
    lengths = [group["length_m"] for group in groups]
    mean_squares = [group["mean_square_s2"] for group in groups]
    slope, intercept = st.linear_regression(lengths, mean_squares)
    return slope, intercept, origin_slope(groups)


def fit_models(groups):
    """小振幅の単振り子4モデルを訓練群だけで確定する。

    T ≈ 2π√(L/g) を二乗すると T² ≈ (4π²/g)L。
    そのため、当てはめた傾き a > 0 から g = 4π²/a を推定できる。
    """
    slope, intercept, origin = coefficients(groups)
    if slope <= 0 or origin <= 0:
        raise ValueError("正の傾きを推定できません。長さ・往復数・計測時間を確認してください。")
    if any(slope * group["length_m"] + intercept <= 0 for group in groups):
        raise ValueError("回帰から正の周期を推定できません。計測や単位を確認してください。")

    return {
        "free": {
            "kind": "free",
            "slope_s2_per_m": slope,
            "intercept_s2": intercept,
            "gravity_m_s2": GRAVITY_FACTOR / slope,
        },
        "origin": {
            "kind": "origin",
            "slope_s2_per_m": origin,
            "intercept_s2": 0.0,
            "gravity_m_s2": GRAVITY_FACTOR / origin,
        },
        "reference": {
            "kind": "reference",
            "slope_s2_per_m": GRAVITY_FACTOR / REFERENCE_G,
            "intercept_s2": 0.0,
            "gravity_m_s2": REFERENCE_G,
        },
        "mean": {
            "kind": "mean",
            # 長さの情報を予測に使わない比較用モデル。
            "mean_period_s": st.mean(group["mean_s"] for group in groups),
        },
    }


def predict(model, length):
    """確定済みモデルと長さ(m)から周期(s)を予測する。再学習はしない。"""
    if model["kind"] == "mean":
        return model["mean_period_s"]
    period_square = (
        length * model["slope_s2_per_m"] + model["intercept_s2"]
    )
    if period_square <= 0 or not math.isfinite(period_square):
        raise ValueError("正の周期が得られません。長さ・往復数・計測時間を確認してください。")
    return math.sqrt(period_square)


# ----------------------------------------------------------------------
# 3. 校正の不確かさ・測定確認ルールを訓練情報で確定する
# ----------------------------------------------------------------------

def _quantile(values, q):
    """昇順の標本の線形補間による分位点（Type 7）。"""
    position = (len(values) - 1) * q
    index = int(position)
    next_index = min(index + 1, len(values) - 1)
    fraction = position - index
    return values[index] + (values[next_index] - values[index]) * fraction


def _interval(values, valid, draws):
    """有効回が90%以上なら両端のパーセンタイルを求める。"""
    if valid < math.ceil(draws * 0.90):
        return None
    ordered = sorted(values)
    return [_quantile(ordered, 0.025), _quantile(ordered, 0.975)]


def bootstrap(groups, draws, seed):
    """訓練の長さ群を丸ごと復元抽出するクラスタ・ブートストラップ。

    群を同数だけ再抽出して係数を求め直し、長さ群の選び方を変えたときの
    推定値のばらつきを近似する。反復試行を別々に再抽出しない。
    固定長さを使う実験では感度分析に近く、厳密な被覆率は保証しない。
    """
    rng = random.Random(int(seed))
    draws = int(draws)
    free_gravities = []
    origin_gravities = []
    intercepts = []

    for _ in range(draws):
        sample = [rng.choice(groups) for _ in groups]

        # 原点を通るモデルは、同一長さだけの標本でも傾きを推定できる。
        origin = origin_slope(sample)
        if origin > 0 and math.isfinite(GRAVITY_FACTOR / origin):
            origin_gravities.append(GRAVITY_FACTOR / origin)

        # 切片自由では長さが一種類しかないと、直線は一意に定まらない。
        if len({group["length_m"] for group in sample}) < 2:
            continue
        slope, intercept, _origin = coefficients(sample)
        valid = (
            slope > 0
            and math.isfinite(GRAVITY_FACTOR / slope)
            and all(
                slope * group["length_m"] + intercept > 0
                for group in groups
            )
        )
        if valid:
            free_gravities.append(GRAVITY_FACTOR / slope)
            intercepts.append(intercept)

    free_valid = len(free_gravities)
    origin_valid = len(origin_gravities)
    return {
        "method": "length_cluster_percentile",
        "draws": draws,
        "seed": int(seed),
        "confidence": 0.95,
        "free_valid": free_valid,
        "origin_valid": origin_valid,
        "free_gravity_ci_m_s2": _interval(free_gravities, free_valid, draws),
        "free_intercept_ci_s2": _interval(intercepts, free_valid, draws),
        "origin_gravity_ci_m_s2": _interval(origin_gravities, origin_valid, draws),
    }


def fit_review_rule(train, free_model):
    """訓練残差から、測定記録を再確認するときの目安を作る。

    中央値から離れた残差をMAD（絶対偏差中央値）で測る。
    1.4826倍は正規分布の標準偏差に対応する尺度の近似。
    3.5倍・最低1msはこの教材の確認ルールで、統計的検定ではない。
    候補に印を付けるだけで、回帰からの削除は一切行わない。
    """
    residuals = [
        predict(free_model, length) - period
        for length, _trial, period in train
    ]
    centre = st.median(residuals)
    mad = st.median(abs(residual - centre) for residual in residuals)
    threshold = max(0.001, 3.5 * 1.4826 * mad)
    return {
        "method": "train_residual_median_mad",
        "center_s": centre,
        "mad_s": mad,
        "threshold_s": threshold,
        "min_threshold_s": 0.001,
        "scale": 1.4826,
        "multiplier": 3.5,
    }


def calibrate(train, draws, seed):
    """はじむからの呼出入口1：訓練群のみで校正を完結する。"""
    groups = summarize(train)
    models = fit_models(groups)
    return _json({
        "models": models,
        "bootstrap": bootstrap(groups, draws, seed),
        "review_rule": fit_review_rule(train, models["free"]),
        "train_groups": groups,
    })


# ----------------------------------------------------------------------
# 4. 校正済みモデルの予測を評価する
# ----------------------------------------------------------------------

def _score(rows, predictions):
    """周期の秒残差を試行等重みと長さ群等重みの両方で集計する。

    T²の最小二乗は訓練目的、秒単位のMAE/RMSEは評価目的であり、
    最小二乗で学習したモデルが必ず最小MAEになるわけではない。
    """
    residuals = [prediction - row[2] for row, prediction in zip(rows, predictions)]
    by_length = {}
    for (length, _trial, _period), residual in zip(rows, residuals):
        by_length.setdefault(length, []).append(residual)
    group_absolute = [
        st.mean(abs(residual) for residual in group)
        for group in by_length.values()
    ]
    group_squares = [
        st.mean(residual * residual for residual in group)
        for group in by_length.values()
    ]
    return {
        "mae_s": st.mean(abs(residual) for residual in residuals),
        "rmse_s": math.sqrt(st.mean(residual * residual for residual in residuals)),
        "bias_s": st.mean(residuals),
        "group_mae_s": st.mean(group_absolute),
        "group_rmse_s": math.sqrt(st.mean(group_squares)),
    }


def evaluate_split(rows, side, models, rule):
    """分割された行の予測と指標を返す。係数・確認基準は更新しない。"""
    predictions = {
        key: [predict(model, length) for length, _trial, _period in rows]
        for key, model in models.items()
    }
    for name, model in models.items():
        model[side] = _score(rows, predictions[name])

    observations = []
    for index, (length, trial, period) in enumerate(rows):
        free_residual = predictions["free"][index] - period
        observations.append({
            "length_m": length,
            "trial": trial,
            "period_s": period,
            "split": side,
            "predictions_s": {
                key: values[index] for key, values in predictions.items()
            },
            "residual_s": free_residual,
            "review": abs(free_residual - rule["center_s"]) > rule["threshold_s"],
        })
    return observations


# ----------------------------------------------------------------------
# 5. 任意：測定器の最小目盛から不確かさを求める
# ----------------------------------------------------------------------

def instrument_uncertainty(observations, raw_rows, resolution):
    """単独試行でのgのタイプB標準不確かさ（目盛の丸めのみ）。

    丸め誤差が一様な矩形分布(-Δ/2, +Δ/2)なら標準不確かさはΔ/√12。
    g = 4π²L/T² のLとTの偏微分を用い、独立な一次誤差伝播をする。
    校正偏差や人の反応時間は含まないので、実験全体の不確かさとは別。
    回帰のブートストラップ区間には足し合わせない。
    """
    if not resolution:
        return None

    length_resolution_mm, time_resolution_s = resolution
    u_length = length_resolution_mm / 1000 / math.sqrt(12)
    u_elapsed = time_resolution_s / math.sqrt(12)

    # 測定行のキーで総時間・往復数を結び直す。行順には依存しない。
    time_by_trial = {
        (length, trial, side): (cycles, elapsed)
        for length, trial, cycles, elapsed, side in raw_rows
    }
    records = []
    for row in observations:
        length = row["length_m"]
        trial = row["trial"]
        period = row["period_s"]
        side = row["split"]
        cycles, elapsed = time_by_trial[length, trial, side]

        u_period = u_elapsed / cycles
        gravity = GRAVITY_FACTOR * length / period**2
        # u(g)/g = √((u(L)/L)² + (2u(T)/T)²)
        u_gravity = gravity * math.hypot(u_length / length, 2 * u_period / period)
        records.append({
            "length_m": length,
            "trial": trial,
            "split": side,
            "u_length_m": u_length,
            "u_period_s": u_period,
            "single_trial_g_m_s2": gravity,
            "u_single_trial_g_m_s2": u_gravity,
            "large_relative_uncertainty": max(
                u_length / length, u_elapsed / elapsed
            ) > 0.1,
        })
    return {
        "length_resolution_mm": length_resolution_mm,
        "time_resolution_s": time_resolution_s,
        "method": "rectangular_type_b_first_order_independent",
        "records": records,
    }


def evaluate(train, test, calibration, raw_rows, resolution):
    """はじむからの呼出入口2：訓練・評価の予測と測定情報をまとめる。"""
    fit = json.loads(calibration)
    models = fit["models"]
    rule = fit["review_rule"]

    observations = []
    # CSV出力もこの順で返す。各分割の内部では測定行の順を維持する。
    for side, rows in (("train", train), ("test", test)):
        observations.extend(evaluate_split(rows, side, models, rule))

    result = {
        "bootstrap": fit["bootstrap"],
        "review_rule": rule,
        "embedded_python_version": platform.python_version(),
        "instrument_resolution": instrument_uncertainty(
            observations, raw_rows, resolution
        ),
        "models": models,
        "groups": {"train": fit["train_groups"], "test": summarize(test)},
        "observations": observations,
        "review_count": {
            side: sum(
                row["review"] for row in observations if row["split"] == side
            )
            for side in ("train", "test")
        },
    }

    # 旧版の利用者が同じJSONキーとpredictions.csvを引き続き使えるようにする。
    model = models["free"]
    result.update(
        slope_s2_per_m=model["slope_s2_per_m"],
        intercept_s2=model["intercept_s2"],
        gravity_m_s2=model["gravity_m_s2"],
        baseline_s=models["mean"]["mean_period_s"],
        baseline_mae_s=models["mean"]["test"]["mae_s"],
        mae_s=model["test"]["mae_s"],
        rmse_s=model["test"]["rmse_s"],
        predictions=[
            row["predictions_s"]["free"]
            for row in observations if row["split"] == "test"
        ],
    )
    return _json(result)
