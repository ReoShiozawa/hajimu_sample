"""はじむで生成したXLSXとSVGを、人が読みやすいHTMLに変換する表示層。

集計値を再計算してしまうとExcelとの不一致が起こるため、
金額・率・目標との差は必ずはじむが生成したセルから取得する。
"""

from decimal import Decimal, InvalidOperation
from html import escape
from pathlib import Path
from string import Template
from xml.etree import ElementTree as ET


BASE = Path(__file__).resolve().parent
MAX_DATA_ROWS = 1000


def number(value):
    """表示形式・図の長さに使う有限な数値を得る。未設定などの文字列はNone。"""
    try:
        result = Decimal(value)
        return result if result.is_finite() else None
    except InvalidOperation:
        return None


def formatted(value, kind="text"):
    """値の種類によって桁区切り・円・%を表示し、HTMLとして安全な文字列にする。

    Excelの率0.6は60.0%と描画するだけで、元の値は変更しない。
    escape()で「<」「&」などを文字として表示し、HTMLのタグにしない。
    """
    if kind == "text":
        return escape(value)

    numeric = number(value)
    if numeric is None:
        return escape(value)
    if kind == "percent":
        return f"{numeric * 100:,.1f}%"
    return f"{numeric:,.0f}" + (" 円" if kind == "yen" else "")


def rows(cells, columns):
    """セル番地の辞書を、見出しを除く二次元配列に変換する。

    Excelの各シートではA列に必ず分類キーがあるため、
    2行目からA列に実データがある行だけを取り出す。
    """
    return [
        [cells.get(column + str(row), "") for column in columns]
        for row in range(2, MAX_DATA_ROWS + 2)
        if "A" + str(row) in cells
    ]


def negative_class(value):
    """負の数なら警告色を付ける。負号そのものも残し、色だけには頼らない。"""
    numeric = number(value)
    return "negative" if numeric is not None and numeric < 0 else ""


def card(title, value, kind, subtitle, accent=False):
    """タイトル・値・説明を持つKPIカード。"""
    emphasis = "accent" if accent else ""
    return (
        f'<div class="metric {emphasis}">'
        f'<span class="metric-title">{escape(title)}</span>'
        f'<strong class="{negative_class(value)}">{formatted(value, kind)}</strong>'
        f'<span class="metric-sub">{escape(subtitle)}</span>'
        '</div>'
    )


def table_cell(value, kind):
    """表示文字列とは別に、ソート用の生の数値をdata-numberへ保存する。"""
    numeric = number(value) if kind != "text" else None
    css_class = " numeric" if kind != "text" else ""
    if numeric is not None and numeric < 0:
        css_class += " negative"
    sort_key = f' data-number="{numeric}"' if numeric is not None else ""
    return f'<td class="{css_class}"{sort_key}>{formatted(value, kind)}</td>'


def table(table_id, cells, columns, kinds, store_col=None, search=False):
    """シートからテーブルを組み立てる。

    kindsとcolumnsは1対1。店舗で絞り込める表にはstore_colを指定する。
    data-*属性はJavaScriptが使う追加情報で、画面上には直接出ない。
    CSV由来の店名などは属性の中でもescape(quote=True)で引用符を無害化する。
    """
    headers = [cells[column + "1"] for column in columns]
    body = []
    for row in rows(cells, columns):
        store_attr = (
            f' data-store="{escape(row[store_col], quote=True)}"'
            if store_col is not None else ""
        )
        values = "".join(table_cell(value, kind) for value, kind in zip(row, kinds))
        body.append(f'<tr{store_attr}>{values}</tr>')

    # 見出しをボタンにすることで、キーボードでも並べ替えできる。
    head = "".join(
        f'<th scope="col"><button class="sort" type="button">{escape(header)}'
        '<span aria-hidden="true"> ↕</span></button></th>'
        for header in headers
    )
    searchbox = ""
    if search:
        searchbox = (
            f'<label class="search-label" for="{table_id}-search">表を検索</label>'
            f'<input class="search" type="search" id="{table_id}-search"'
            f' data-table="{table_id}" placeholder="商品名、店舗名、日付など"'
            ' autocomplete="off">'
        )
    return (
        f'<div class="table-wrap" data-table-wrap="{table_id}">{searchbox}'
        f'<div class="scroll-table" role="region" aria-label="{escape(table_id)}" tabindex="0">'
        f'<table id="{table_id}"><thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(body)}</tbody></table></div>'
        '<p class="empty" hidden>該当する記録がありません。</p>'
        '<p class="table-count" aria-live="polite"></p></div>'
    )


def comparison_chart(store_rows):
    """各店の売上と目標を同じ尺度の棒と縦線で表示する。"""
    # 店別表のC列=売上、I列=目標売上。全店で共通の最大値を使わなければ
    # 低い売上の店も同じ棒の長さになり、正しい比較ができない。
    amounts = [
        number(row[column]) or Decimal(0)
        for row in store_rows
        for column in (2, 8)
    ]
    max_sales = max(amounts + [Decimal(1)])  # 全額0でもゼロ除算を避ける。
    cards = []

    for row in store_rows:
        name = row[0]
        revenue = row[2]
        gross_profit = row[4]
        operating_profit = row[7]
        sales_target = row[8]
        achievement = row[13]

        # この割合は会計指標ではなく、画面に描く棒の長さだけを計算する。
        bar_width = (number(revenue) or Decimal(0)) / max_sales * 100
        has_budget = operating_profit != "未設定"
        profit = operating_profit if has_budget else gross_profit
        profit_label = "営業利益 " if has_budget else "粗利 "
        note = profit_label + formatted(profit, "yen")

        target_value = number(sales_target)
        target_marker = ""
        if target_value is not None and target_value > 0:
            target_position = target_value / max_sales * 100
            target_marker = (
                f'<i class="target-line" style="left:{target_position:.5f}%" '
                f'title="売上目標 {formatted(sales_target, "yen")}"></i>'
            )
        target_caption = (
            f'<span>目標 {formatted(sales_target, "yen")}</span>'
            if target_value is not None else ""
        )
        rate_text = (
            "" if achievement == "未設定"
            else " / 売上目標 " + formatted(achievement, "percent")
        )
        cards.append(
            '<div class="rank-row"><div class="rank-title">'
            f'<b>{escape(name)}</b><b class="amount">{formatted(revenue, "yen")}</b></div>'
            '<div class="bar-track" aria-hidden="true">'
            f'<span style="width:{bar_width:.5f}%"></span>{target_marker}</div>'
            f'<div class="rank-target">{target_caption}</div>'
            f'<div class="rank-meta {negative_class(profit)}">{note}{rate_text}</div></div>'
        )
    return "".join(cards)


def overview_values(cells, row_kinds, mark_negative=False):
    """概要シートのA列（項目名）とB列（値）から説明リストの各項目を作る。"""
    parts = []
    for row, kind in row_kinds:
        title = cells[f"A{row}"]
        value = cells[f"B{row}"]
        attr = f' class="{negative_class(value)}"' if mark_negative else ""
        parts.append(
            f'<div><dt>{escape(title)}</dt>'
            f'<dd{attr}>{formatted(value, kind)}</dd></div>'
        )
    return "".join(parts)


def render_dashboard(stage, sheets):
    """各シートをHTMLテンプレートに挿入し、1ファイルにまとめる。

    HTML・CSS・JavaScriptを別々の教材ソースとして保持し、
    生成時だけ埋め込むことで出力はネットワーク不要の単一HTMLになる。
    """
    overview, products, days, sales, stores, store_products, store_days = sheets
    css = (BASE / "dashboard.css").read_text(encoding="utf-8")
    script = (BASE / "dashboard.js").read_text(encoding="utf-8")
    template = Template((BASE / "dashboard.template.html").read_text(encoding="utf-8"))

    # SVGは固定のコードでplotが生成したもの。表示データとともにHTMLへ埋め込む。
    svg_tree = ET.parse(stage / "trends.svg")
    svg = ET.tostring(svg_tree.getroot(), encoding="unicode")
    store_rows = rows(stores, "ABCDEFGHIJKLMN")

    store_options = "".join(
        f'<option value="{escape(row[0], quote=True)}">{escape(row[0])}</option>'
        for row in store_rows
    )
    has_budget = overview["B14"] != "未設定"
    operating_hint = "粗利 − 固定費" if has_budget else "予算CSVで固定費を設定"
    cards = "".join([
        card("売上", overview["B6"], "yen", "販売額の合計", True),
        card("粗利", overview["B8"], "yen", "売上 − 原価"),
        card("粗利率", overview["B9"], "percent", "売上が0円なら算出不可"),
        card("営業利益", overview["B15"], "yen", operating_hint),
    ])

    stats = overview_values(
        overview,
        [(7, "yen"), (5, "amount"), (3, "amount"), (4, "amount"), (10, "amount")],
    )
    plans = overview_values(
        overview,
        [(row, "percent" if row in {16, 22} else "yen")
         for row in [14, 16, 17, 18, 19, 20, 21, 22]],
        mark_negative=True,
    )

    # 列順・種類はreport.jpで作ったExcelの各シートと対応させる。
    # 店舗番号の列を指定した3表だけが店名の絞り込み対象となる。
    detail_kinds = ["text", "text"] + ["amount"] * 4 + ["percent"]
    tables = {
        "stores_table": table(
            "stores", stores, "ABCDEFGHIJKLMN",
            ["text"] + ["amount"] * 4 + ["percent"] + ["amount"] * 7 + ["percent"],
        ),
        "products_table": table(
            "products", products, "ABCDEF", ["text"] + ["amount"] * 4 + ["percent"],
        ),
        "days_table": table(
            "days", days, "ABCDEFG", ["text"] + ["amount"] * 5 + ["percent"],
        ),
        "store_products_table": table(
            "store-products", store_products, "ABCDEFG",
            detail_kinds, store_col=0, search=True,
        ),
        "store_days_table": table(
            "store-days", store_days, "ABCDEFG",
            detail_kinds, store_col=0, search=True,
        ),
        "sales_details_table": table(
            "sales-details", sales, "ABCDEFGHI",
            ["text", "text"] + ["amount"] * 6 + ["text"],
            store_col=8, search=True,
        ),
    }

    if has_budget:
        budget_info = (
            "固定費は入力した期間全体の実額として扱います。"
            "損益分岐売上は今の売上構成と粗利率を保った場合の概算（円単位切り上げ）。"
            "粗利率が0以下なら原則算出できません。"
        )
    else:
        budget_info = (
            "固定費や売上目標は0円と仮定せず未設定と表示しています。"
            "--budget で店舗ごとのCSVを指定すると比較できます。"
        )

    # Template.substitute() は未指定プレースホルダーも検出する。
    # 利用者が入力した名称・文字列は上の各関数でHTMLエスケープ済み。
    html = template.substitute(
        css=css,
        script=script,
        period=escape(overview["B2"]),
        budget_status="店舗別予算を含む" if has_budget else "予算未設定・粗利のみ集計",
        budget_badge="設定済み" if has_budget else "予算未設定",
        cards=cards,
        stats=stats,
        trends_svg=svg,
        store_chart=comparison_chart(store_rows),
        plans=plans,
        budget_info=budget_info,
        store_options=store_options,
        **tables,
    )
    (stage / "report.html").write_text(html, encoding="utf-8")
