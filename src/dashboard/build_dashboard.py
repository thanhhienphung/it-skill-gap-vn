# -*- coding: utf-8 -*-
"""Step 13: generate the Power BI dashboard as a Power BI Project (PBIP).

  python src/dashboard/build_dashboard.py

Output in <data>/dashboard/: the display tables (tables/*.csv), the semantic model and the report.
Open skill_gap_dashboard.pbip with Power BI Desktop, select Refresh now, then save as .pbix to share one file.
The .pbix file is not changed by this script: save it again after each run.
Each run writes the report again: change the layout in this script, not in Power BI Desktop.
The folder holds data about job postings, so it stays on the local computer (see .gitignore).

Python computes every figure (steps 9 to 12). The dashboard only filters and displays them.
"""
import json
import os
import shutil
import sys

import pandas as pd

CODE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, CODE)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import MAIN_CONFIG  # noqa: E402
from dashboard_tables import EXPLANATION_ITEMS, SCENARIO, build_tables  # noqa: E402

DATA_DIR = os.environ.get("KLTN_DATA") or os.path.join(os.path.dirname(CODE), "data", "job_postings_2026")
OUT = os.path.join(DATA_DIR, "dashboard")
NAME = "skill_gap_dashboard"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
NAVY, GOLD, LIGHT, INK, GREY = "#2A2B86", "#FCAF16", "#B8B9DD", "#222222", "#666666"
PANEL, BORDER = "#EEEEF8", "#D9D9E3"

# --------------------------------------------------------------------------- #
# Semantic model
# --------------------------------------------------------------------------- #
PERCENT, INTEGER, INDEX = "0.0%", "#,0", "+0.000;-0.000;0.000"
FORMATS = {"Nửa đầu 2026": PERCENT, "Nửa cuối 2026": PERCENT, "Năm 2025": PERCENT, "Năm 2026": PERCENT, "Tỷ lệ cầu": PERCENT,
           "Tỷ lệ cung": PERCENT, "Chỉ số": INDEX, "Điểm ưu tiên": "0.00"}
SORT_BY = {("TinTuyenDung", "Tháng"): "Thứ tự tháng", ("TinTuyenDung", "Cấp bậc"): "Thứ tự cấp bậc", ("MucGiaiThich", "Mục"): "Thứ tự"}
KEYS = {("KyNang", "Kỹ năng"), ("KichBan", "Mã kịch bản"), ("TinTuyenDung", "Mã tin")}
RELATIONSHIPS = [("TinKyNang", "Mã tin", "TinTuyenDung", "Mã tin"), ("TinKyNang", "Kỹ năng", "KyNang", "Kỹ năng"),
                 ("KhoangCach", "Kỹ năng", "KyNang", "Kỹ năng"), ("NhanVien", "Kỹ năng", "KyNang", "Kỹ năng"),
                 ("KhuyenNghi", "Kỹ năng", "KyNang", "Kỹ năng"), ("KhuyenNghi", "Mã kịch bản", "KichBan", "Mã kịch bản")]


def count_recommendation(condition):
    return (f"COALESCE(CALCULATE(COUNTROWS(KhuyenNghi), {condition}, KhuyenNghi[Phạm vi] = \"Dự án cần\"), 0)")


PROJECT = 'KhuyenNghi[Phạm vi] = "Dự án cần"'
MEASURES = {
    "TinTuyenDung": [("Số tin", "COUNTROWS(TinTuyenDung)", INTEGER),
                     ("Số nguồn", "DISTINCTCOUNT(TinTuyenDung[Nguồn])", INTEGER)],
    "TinKyNang": [("Số kỹ năng", "DISTINCTCOUNT(TinKyNang[Kỹ năng])", INTEGER),
                  ("Tỷ lệ tin nhắc đến", "DIVIDE(DISTINCTCOUNT(TinKyNang[Mã tin]), [Số tin])", PERCENT),
                  ("Kỹ năng mỗi tin", "DIVIDE(COUNTROWS(TinKyNang), [Số tin])", "0.0")],
    "KyNang": [("Tỷ lệ nửa đầu 2026", "MAX(KyNang[Nửa đầu 2026])", PERCENT), ("Tỷ lệ nửa cuối 2026", "MAX(KyNang[Nửa cuối 2026])", PERCENT),
               ("Tỷ lệ 2025", "MAX(KyNang[Năm 2025])", PERCENT), ("Tỷ lệ 2026", "MAX(KyNang[Năm 2026])", PERCENT),
               ("Tăng nửa năm", "[Tỷ lệ nửa cuối 2026] - [Tỷ lệ nửa đầu 2026]", "+0.0%;-0.0%;0.0%"),
               ("Thay đổi 2025-2026", "[Tỷ lệ 2026] - [Tỷ lệ 2025]", "+0.0%;-0.0%;0.0%")],
    "KhoangCach": [("Cầu", "AVERAGE(KhoangCach[Tỷ lệ cầu])", PERCENT), ("Cung", "AVERAGE(KhoangCach[Tỷ lệ cung])", PERCENT),
                   ("Trục cầu", "[Cầu]", "0%"), ("Trục cung", "[Cung]", "0%"),
                   ("Màu trạng thái", f'IF(MAX(KhoangCach[Trạng thái]) = "Căng", "{GOLD}", "{LIGHT}")', None),
                   ("Chỉ số khoảng cách", "AVERAGE(KhoangCach[Chỉ số])", INDEX),
                   ("Số tài khoản GitHub", "AVERAGE(KhoangCach[Tài khoản GitHub])", INTEGER),
                   ("Kỹ năng so được", "DISTINCTCOUNT(KhoangCach[Kỹ năng])", INTEGER),
                   ("Kỹ năng căng", 'COALESCE(CALCULATE(DISTINCTCOUNT(KhoangCach[Kỹ năng]), KhoangCach[Trạng thái] = "Căng"), 0)', INTEGER)],
    "ChuyenDoi": [("Số người", "SUM(ChuyenDoi[Số người dư])", "0"), ("Điểm kỹ năng đích", "MAX(ChuyenDoi[Điểm ưu tiên])", "0.00")],
    "NhanVien": [("Số nhân viên", "DISTINCTCOUNT(NhanVien[Mã nhân viên])", INTEGER),
                 ("Mức thành thạo", f"IF(CALCULATE(COUNTROWS(KhuyenNghi), {PROJECT}) > 0, MAX(NhanVien[Mức]))", "0")],
    "KhuyenNghi": [("Số người cần", f"CALCULATE(SUM(KhuyenNghi[Cần]), {PROJECT})", INTEGER),
                   ("Đã đạt mức", f"CALCULATE(SUM(KhuyenNghi[Đạt mức]), {PROJECT})", INTEGER),
                   ("Số người thiếu", f"COALESCE(CALCULATE(SUM(KhuyenNghi[Thiếu]), {PROJECT}), 0)", INTEGER),
                   ("Kỹ năng thiếu người", count_recommendation("KhuyenNghi[Thiếu] > 0"), INTEGER),
                   ("Kỹ năng dự án cần", f"COALESCE(CALCULATE(COUNTROWS(KhuyenNghi), {PROJECT}), 0)", INTEGER),
                   ("Ưu tiên", "MAX(KhuyenNghi[Điểm ưu tiên])", "0.00"),
                   ("Tuyển mới", count_recommendation('LEFT(KhuyenNghi[Khuyến nghị], 5) = "Tuyển" || LEFT(KhuyenNghi[Khuyến nghị], 4) = "Thuê"'), INTEGER),
                   ("Đào tạo nội bộ", count_recommendation('KhuyenNghi[Khuyến nghị] = "Đào tạo"'), INTEGER),
                   ("Đào tạo và tuyển", count_recommendation('KhuyenNghi[Khuyến nghị] = "Đào tạo + tuyển"'), INTEGER),
                   ("Đủ người", count_recommendation('KhuyenNghi[Khuyến nghị] = "Đủ người"'), INTEGER),
                   ("Cần thận trọng", count_recommendation('KhuyenNghi[Thận trọng] = "Có"'), INTEGER),
                   ("Theo dõi", 'COALESCE(CALCULATE(COUNTROWS(KhuyenNghi), KhuyenNghi[Khuyến nghị] = "Theo dõi", '
                                "REMOVEFILTERS(KhuyenNghi[Phạm vi])), 0)", INTEGER),
                   ("Kỹ năng đang xem", 'IF(COUNTROWS(KhuyenNghi) = 1, MAX(KhuyenNghi[Kỹ năng]) & ": " & MAX(KhuyenNghi[Khuyến nghị]), '
                                        '"Chọn một kỹ năng trong bảng bên trái")', None),
                   ("Nội dung", "IF(COUNTROWS(KhuyenNghi) = 1, SWITCH(MAX(MucGiaiThich[Thứ tự]), "
                    + ", ".join(f"{i}, MAX(KhuyenNghi[{c}])" for i, c in enumerate(EXPLANATION_ITEMS, 1)) + '), "-")', None)],
}


def column_type(series):
    kind = series.dtype.kind
    return ("int64", "Int64.Type") if kind in "iu" else ("double", "type number") if kind == "f" else ("string", "type text")


def number_format(fmt):
    """Vietnamese decimal comma on every computer: the format string is the formatted number itself, in quotes."""
    if not fmt or fmt in ("0", "0%"):
        return {"formatString": fmt} if fmt else {}
    return {"formatStringDefinition": {"expression": f'"""" & FORMAT(SELECTEDMEASURE(), "{fmt}", "vi-VN") & """"'}}


def semantic_model(tables):
    model_tables = []
    for name, table in tables.items():
        columns, m_types = [], []
        for c in table.columns:
            kind, m_type = column_type(table[c])
            column = {"name": c, "dataType": kind, "sourceColumn": c, "summarizeBy": "none"}
            if c in FORMATS and kind == "double":
                column["formatString"] = FORMATS[c]
            if (name, c) in SORT_BY:
                column["sortByColumn"] = SORT_BY[(name, c)]
            if (name, c) in KEYS:
                column["isKey"] = True
            if c.startswith("Thứ tự") or c in ("Mã tin", "Mã kịch bản"):
                column["isHidden"] = True
            columns.append(column)
            m_types.append(f'{{"{c}", {m_type}}}')
        query = ["let", f'    Source = Csv.Document(File.Contents(DataFolder & "\\{name}.csv"), '
                        f'[Delimiter = ",", Columns = {len(table.columns)}, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
                 "    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
                 f'    Typed = Table.TransformColumnTypes(Promoted, {{{", ".join(m_types)}}}, "en-US")', "in", "    Typed"]
        entry = {"name": name, "columns": columns,
                 "partitions": [{"name": name, "mode": "import", "source": {"type": "m", "expression": query}}]}
        if name in MEASURES:
            entry["measures"] = [{"name": n, "expression": e, **number_format(fmt)}
                                 for n, e, fmt in MEASURES[name]]
        model_tables.append(entry)
    folder = os.path.join(OUT, "tables").replace('"', '""')
    return {"compatibilityLevel": 1605, "model": {
        "culture": "vi-VN", "sourceQueryCulture": "en-US", "defaultPowerBIDataSourceVersion": "powerBI_V3",
        "dataAccessOptions": {"legacyRedirects": True, "returnErrorValuesAsNull": True},
        "tables": model_tables,
        "relationships": [{"name": f"{a}_{c}", "fromTable": a, "fromColumn": b, "toTable": c, "toColumn": d}
                          for a, b, c, d in RELATIONSHIPS],
        "expressions": [{"name": "DataFolder", "kind": "m", "expression":
                         f'"{folder}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]'}],
        "annotations": [{"name": "__PBI_TimeIntelligenceEnabled", "value": "0"}]}}


# --------------------------------------------------------------------------- #
# Report: small helpers for the PBIR format
# --------------------------------------------------------------------------- #
def lit(value):
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, (int, float)):
        text = f"{value}D"
    else:
        text = "'" + value.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": text}}}


def color(value):
    return {"solid": {"color": lit(value)}}


def props(**kwargs):
    return [{"properties": {k: v if isinstance(v, dict) else lit(v) for k, v in kwargs.items()}}]


def field(ref):
    """'Table[Column]' or 'Table{Measure}' -> query expression."""
    kind = "Measure" if "{" in ref else "Column"
    table, name = ref[:-1].split("{" if kind == "Measure" else "[")
    return {kind: {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def projection(ref, title=None):
    f = field(ref)
    name = next(iter(f.values()))["Property"]
    out = {"field": f, "queryRef": f"{ref.split('[')[0].split('{')[0]}.{name}", "nativeQueryRef": name}
    if title:
        out["displayName"] = title
    return out


def with_source(ref, alias):
    f = field(ref)
    next(iter(f.values()))["Expression"] = {"SourceRef": {"Source": alias}}
    return f


def in_filter(ref, values):
    table = ref.split("[")[0]
    return {"Version": 2, "From": [{"Name": "a", "Entity": table, "Type": 0}],
            "Where": [{"Condition": {"In": {"Expressions": [with_source(ref, "a")],
                                            "Values": [[{"Literal": {"Value": f"'{v}'"}}] for v in values]}}}]}


def filter_in(name, ref, values):
    return {"name": name, "field": field(ref), "type": "Categorical", "filter": in_filter(ref, values)}


def filter_top(name, ref, measure, n):
    table, m_table = ref.split("[")[0], measure.split("{")[0]
    sources = [{"Name": "a", "Entity": table, "Type": 0}] + ([{"Name": "m", "Entity": m_table, "Type": 0}] if m_table != table else [])
    query = {"Version": 2, "From": sources,
             "Select": [{**with_source(ref, "a"), "Name": "field"}],
             "OrderBy": [{"Direction": 2, "Expression": with_source(measure, "m" if m_table != table else "a")}], "Top": n}
    return {"name": name, "field": field(ref), "type": "TopN", "filter": {
        "Version": 2, "From": [{"Name": "subquery", "Expression": {"Subquery": {"Query": query}}, "Type": 2},
                               {"Name": "a", "Entity": table, "Type": 0}],
        "Where": [{"Condition": {"In": {"Expressions": [with_source(ref, "a")],
                                        "Table": {"SourceRef": {"Source": "subquery"}}}}}]}}


def series_color(ref, value, hex_color):
    return {"properties": {"fill": color(hex_color)}, "selector": {"data": [{"scopeId": {"Comparison": {
        "ComparisonKind": 0, "Left": field(ref), "Right": {"Literal": {"Value": f"'{value}'"}}}}}]}}


def measure_color(ref, hex_color):
    return {"properties": {"fill": color(hex_color)}, "selector": {"metadata": projection(ref)["queryRef"]}}


def container(title=None, subtitle=None, background="#FFFFFF", border=True):
    out = {"background": props(show=True, color=color(background), transparency=0),
           "border": props(show=border, color=color(BORDER), radius=6),
           "visualHeader": props(show=False), "dropShadow": props(show=False),
           "title": props(show=bool(title), **({"text": title, "fontColor": color(INK), "fontSize": 11, "bold": True,
                                                "titleWrap": True, "fontFamily": "Segoe UI Semibold"} if title else {}))}
    if subtitle:
        out["subTitle"] = props(show=True, text=subtitle, fontColor=color(GREY), fontSize=9, titleWrap=True)
    return out


class Page:
    def __init__(self, code, title, heading):
        self.code, self.title, self.visuals, self.no_filter = code, title, [], []
        self.text("header", (0, 0, 1280, 64), heading, 18, "#FFFFFF", NAVY)

    def add(self, name, box, visual_type, roles=None, objects=None, look=None, sort=None, filters=None, sync=None):
        x, y, w, h = box
        z = 1000 * (len(self.visuals) + 1)
        visual = {"visualType": visual_type, "drillFilterOtherVisuals": True}
        if roles:
            visual["query"] = {"queryState": {r: {"projections": [projection(*(p if isinstance(p, tuple) else (p,))) for p in ps]}
                                              for r, ps in roles.items()}}
            for p in visual["query"]["queryState"].get("Category", {"projections": []})["projections"]:
                p["active"] = True
            if sort:
                visual["query"]["sortDefinition"] = {"sort": [{"field": field(sort), "direction": "Descending"}], "isDefaultSort": False}
        if objects:
            visual["objects"] = objects
        visual["visualContainerObjects"] = look or container()
        if sync:
            visual["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
        entry = {"$schema": f"{SCHEMA}/visualContainer/2.4.0/schema.json", "name": f"{self.code}_{name}",
                 "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z}, "visual": visual}
        if filters:
            entry["filterConfig"] = {"filters": filters}
        self.visuals.append(entry)
        return entry["name"]

    def text(self, name, box, text, size, text_color, background=None, bold=True):
        style = {"fontFamily": "Segoe UI Semibold" if bold else "Segoe UI", "fontSize": f"{size}pt", "color": text_color}
        run = {"value": text, "textStyle": style}
        look = container(background=background or "#FFFFFF", border=False)
        if not background:
            look["background"] = props(show=False)
        self.add(name, box, "textbox", objects={"general": [{"properties": {"paragraphs": [{"textRuns": [run]}]}}]}, look=look)

    def slicer(self, name, box, ref, title, default=None, sync=None):
        objects = {"data": props(mode="Dropdown"), "header": props(show=False),
                   "items": props(fontColor=color(INK), textSize=10, background=color("#FFFFFF")),
                   "selection": props(singleSelect=default is not None, strictSingleSelect=default is not None)}
        if default:
            objects["general"] = [{"properties": {"filter": {"filter": in_filter(ref, [default])}}}]
        look = container(title, border=False)
        look["title"] = props(show=True, text=title, fontColor=color(GREY), fontSize=9)
        self.add(name, box, "slicer", {"Values": [ref]}, objects, look, sync=sync)

    def card(self, name, box, ref, title, accent=NAVY, size=22):
        objects = {"labels": props(color=color(accent), fontSize=size, labelDisplayUnits=1, fontFamily="Segoe UI Semibold"),
                   "categoryLabels": props(show=False)}
        look = container(title, background=PANEL, border=False)
        look["title"] = props(show=True, text=title, fontColor=color(INK), fontSize=10, titleWrap=True)
        return self.add(name, box, "card", {"Values": [ref]}, objects, look)

    def bars(self, name, box, category, values, title, subtitle=None, colors=None, sort=None, filters=None,
             labels=True, category_width=40):
        roles = {"Category": [category], "Y": values}
        if sort and sort not in [v[0] if isinstance(v, tuple) else v for v in values]:
            roles["Tooltips"] = [sort]  # a chart sorts only by a field that it holds
        objects = {"categoryAxis": props(show=True, showAxisTitle=False, fontSize=10, labelColor=color(INK), maxMarginFactor=category_width,
                                         preferredCategoryWidth=20, innerPadding=25),
                   "valueAxis": props(show=False, showAxisTitle=False, gridlineShow=False),
                   "labels": props(show=labels, fontSize=9, color=color(INK), labelDisplayUnits=1, labelPosition="OutsideEnd"),
                   "legend": props(show=len(values) > 1, position="Top", fontSize=9, labelColor=color(INK), showTitle=False)}
        if colors:
            objects["dataPoint"] = colors
        return self.add(name, box, "clusteredBarChart", roles, objects, container(title, subtitle), sort, filters)

    def table(self, name, box, columns, title, subtitle=None, sort=None, filters=None, widths=None, extra=None, size=10):
        refs = [c[0] if isinstance(c, tuple) else c for c in columns]
        objects = {"grid": props(gridHorizontal=True, gridHorizontalColor=color("#E5E5EC"), gridVertical=False, rowPadding=3, textSize=size),
                   "columnHeaders": props(fontColor=color(INK), backColor=color(PANEL), bold=True, fontSize=size, wordWrap=True,
                                          autoSizeColumnWidth=not widths),
                   "values": props(fontColorPrimary=color(INK), fontColorSecondary=color(INK), backColorPrimary=color("#FFFFFF"),
                                   backColorSecondary=color("#FFFFFF"), wordWrap=True, fontSize=size),
                   "total": props(totals=False)}
        if widths:
            objects["columnWidth"] = [{"properties": {"value": lit(w)}, "selector": {"metadata": projection(r)["queryRef"]}}
                                      for r, w in zip(refs, widths)]
        objects.update(extra or {})
        return self.add(name, box, "tableEx", {"Values": columns}, objects, container(title, subtitle), sort, filters)


# --------------------------------------------------------------------------- #
# The four pages (thesis table 3.9)
# --------------------------------------------------------------------------- #
def market_page(n_first_half, n_second_half, n_clear):
    clear = f"{n_clear} mức chênh đủ rõ" if n_clear else "chưa mức chênh nào đủ rõ"
    p = Page("market", "1. Thị trường", "Tổng quan thị trường kỹ năng IT năm 2026")
    p.slicer("source", (690, 6, 180, 54), "TinTuyenDung[Nguồn]", "Nguồn tin")
    p.slicer("level", (880, 6, 180, 54), "TinTuyenDung[Cấp bậc]", "Cấp bậc")
    p.slicer("category", (1070, 6, 195, 54), "KyNang[Nhóm kỹ năng]", "Nhóm kỹ năng")
    for i, (ref, title) in enumerate([("TinTuyenDung{Số tin}", "Tin tuyển dụng"), ("TinTuyenDung{Số nguồn}", "Nguồn tin"),
                                      ("TinKyNang{Số kỹ năng}", "Kỹ năng khác nhau"),
                                      ("TinKyNang{Kỹ năng mỗi tin}", "Kỹ năng trung bình mỗi tin")]):
        p.card(f"card{i}", (15 + i * 315, 76, 305, 72), ref, title)
    p.bars("top", (15, 160, 410, 545), "KyNang[Kỹ năng]", ["TinKyNang{Tỷ lệ tin nhắc đến}"], "20 kỹ năng được nhắc nhiều nhất",
           "Tỷ lệ tin nhắc đến kỹ năng", colors=props(defaultColor=color(NAVY)), sort="TinKyNang{Tỷ lệ tin nhắc đến}",
           filters=[filter_top("top20", "KyNang[Kỹ năng]", "TinKyNang{Tỷ lệ tin nhắc đến}", 20)])
    p.bars("half", (437, 160, 415, 545), "KyNang[Kỹ năng]",
           [("KyNang{Tỷ lệ nửa đầu 2026}", "Nửa đầu 2026"), ("KyNang{Tỷ lệ nửa cuối 2026}", "Nửa cuối 2026")],
           "Kỹ năng tăng nhiều nhất trong năm 2026", f"So riêng từng trang rồi gộp; {n_first_half} và {n_second_half} tin; {clear}",
           colors=[measure_color("KyNang{Tỷ lệ nửa đầu 2026}", LIGHT), measure_color("KyNang{Tỷ lệ nửa cuối 2026}", NAVY)],
           sort="KyNang{Tăng nửa năm}", filters=[filter_in("tested", "KyNang[Xu hướng nửa năm]", ["Tăng", "Giảm", "Chưa rõ"]),
                                                 filter_top("top10", "KyNang[Kỹ năng]", "KyNang{Tăng nửa năm}", 10)])
    p.table("year", (864, 160, 401, 545), [("KyNang[Kỹ năng]", "Kỹ năng"), ("KyNang{Tỷ lệ 2025}", "2025"), ("KyNang{Tỷ lệ 2026}", "2026"),
                                           ("KyNang{Thay đổi 2025-2026}", "Thay đổi"), ("KyNang[Xu hướng 2025-2026]", "Xu hướng")],
            "Kỹ năng thay đổi rõ so với năm 2025", "Tỷ trọng trong tổng lượt kỹ năng; VietJobs 2025, TopCV tháng 7-10/2026",
            sort="KyNang{Thay đổi 2025-2026}", filters=[filter_in("clear", "KyNang[Xu hướng 2025-2026]", ["Tăng", "Giảm"])],
            widths=[122, 52, 52, 66, 62])
    return p


def gap_page():
    p = Page("gap", "2. Khoảng cách cung - cầu", "Khoảng cách cung - cầu kỹ năng")
    p.slicer("threshold", (880, 6, 180, 54), "KhoangCach[Ngưỡng căng]", "Ngưỡng căng", default="25%")
    p.slicer("category", (1070, 6, 195, 54), "KyNang[Nhóm kỹ năng]", "Nhóm kỹ năng")
    p.card("compared", (15, 76, 260, 72), "KhoangCach{Kỹ năng so được}", "Kỹ năng có cả cung và cầu")
    p.card("tight", (285, 76, 260, 72), "KhoangCach{Kỹ năng căng}", "Kỹ năng căng (thiếu người)")
    note = ("Căng: chỉ số khoảng cách (tỷ lệ cầu trừ tỷ lệ cung) dương và thuộc nhóm cao nhất theo ngưỡng đã chọn. "
            "Cung là tỷ lệ tài khoản GitHub tại Việt Nam, quý 1-2/2026; đây là chỉ báo gần đúng, "
            "không phải số người tìm việc.")
    p.text("note", (560, 76, 705, 72), note, 10, GREY, bold=False)
    state = "KhoangCach[Trạng thái]"
    colors = [series_color(state, "Căng", GOLD), series_color(state, "Không căng", LIGHT)]
    for i, (group, title) in enumerate([("Ngôn ngữ lập trình", "Ngôn ngữ lập trình"), ("Chủ đề", "Framework, cơ sở dữ liệu, cloud, AI")]):
        axis = dict(show=True, showAxisTitle=True, fontSize=9, labelColor=color(INK), gridlineColor=color("#EDEDED"),
                    start=0, end=[0.3, 0.16][i], titleFontSize=9)
        p.add(f"scatter{i}", (15 + i * 407, 160, 397, 330), "scatterChart",
              {"Category": ["KhoangCach[Kỹ năng]"], "Series": [state], "X": [("KhoangCach{Trục cung}", "Tỷ lệ cung (GitHub)")],
               "Y": [("KhoangCach{Trục cầu}", "Tỷ lệ cầu (tin tuyển dụng)")]},
              {"categoryAxis": props(**axis), "valueAxis": props(**axis), "dataPoint": colors, "bubbles": props(bubbleSize=-10),
               "categoryLabels": props(show=True, fontSize=9, color=color(INK)),
               "legend": props(show=True, position="Top", fontSize=9, showTitle=False)},
              container(f"Cầu và cung: {title}"), filters=[filter_in(f"group{i}", "KhoangCach[Nhóm so sánh]", [group])])
    p.table("supply", (15, 502, 804, 203), [("KhoangCach[Kỹ năng]", "Kỹ năng"), ("KhoangCach[Nhóm so sánh]", "Nhóm so sánh"),
                                          ("KhoangCach{Số tài khoản GitHub}", "Tài khoản GitHub"), ("KhoangCach{Cung}", "Tỷ lệ cung"),
                                          ("KhoangCach{Cầu}", "Tỷ lệ cầu"), ("KhoangCach[Trạng thái]", "Trạng thái")],
            "Chỉ báo nguồn cung: tài khoản GitHub tại Việt Nam", sort="KhoangCach{Số tài khoản GitHub}", widths=[150, 170, 140, 100, 100, 100])
    p.bars("index", (831, 160, 434, 545), "KhoangCach[Kỹ năng]", ["KhoangCach{Chỉ số khoảng cách}"], "Xếp hạng chỉ số khoảng cách",
           "Màu cam: căng. Số dương: cầu lớn hơn cung, số âm: cung dư",
           colors=[{"properties": {"fill": {"solid": {"color": {"expr": field("KhoangCach{Màu trạng thái}")}}}},
                    "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}], sort="KhoangCach{Chỉ số khoảng cách}")
    return p


def staff_page():
    p = Page("staff", "3. Năng lực nội bộ", "Năng lực nội bộ và nhu cầu dự án (công ty giả lập)")
    p.slicer("scenario", (820, 6, 260, 54), "KichBan[Kịch bản]", "Kịch bản", default=SCENARIO["S1"], sync="scenario")
    p.slicer("team", (1090, 6, 175, 54), "NhanVien[Nhóm]", "Nhóm nhân viên")
    for i, (ref, title) in enumerate([("NhanVien{Số nhân viên}", "Nhân viên"), ("KhuyenNghi{Kỹ năng dự án cần}", "Kỹ năng dự án cần"),
                                      ("KhuyenNghi{Kỹ năng thiếu người}", "Kỹ năng thiếu người"),
                                      ("KhuyenNghi{Số người thiếu}", "Lượt người - kỹ năng còn thiếu")]):
        p.card(f"card{i}", (15 + i * 315, 76, 305, 72), ref, title)
    p.bars("need", (15, 160, 410, 545), "KhuyenNghi[Kỹ năng]", [("KhuyenNghi{Số người cần}", "Cần"), ("KhuyenNghi{Đã đạt mức}", "Đạt mức")],
           "Số người cần và số người đạt mức", "Theo mức thành thạo dự án yêu cầu",
           colors=[measure_color("KhuyenNghi{Số người cần}", GOLD), measure_color("KhuyenNghi{Đã đạt mức}", NAVY)],
           sort="KhuyenNghi{Số người cần}", filters=[filter_in("project", "KhuyenNghi[Phạm vi]", ["Dự án cần"])])
    p.table("reskill", (437, 488, 828, 217), [("ChuyenDoi[Kỹ năng dư]", "Kỹ năng dư"), ("ChuyenDoi{Số người}", "Số người"),
                                             ("ChuyenDoi[Chuyển sang]", "Chuyển sang"), ("ChuyenDoi{Điểm kỹ năng đích}", "Điểm ưu tiên")],
            "Hướng chuyển đổi nhân sự (chỉ KB3)", "Một người có thể thuộc nhiều dòng, không cộng các dòng", widths=[200, 120, 200, 150])
    heat = {"values": props(fontColorPrimary=color(INK), backColorPrimary=color("#FFFFFF"), backColorSecondary=color("#FFFFFF"), fontSize=9)
            + [{"properties": {"backColor": {"solid": {"color": {"expr": {"FillRule": {
                "Input": field("NhanVien{Mức thành thạo}"),
                "FillRule": {"linearGradient2": {"min": {"color": {"Literal": {"Value": "'#F1F1FA'"}}},
                                                 "max": {"color": {"Literal": {"Value": "'#8E90D0'"}}},
                                                 "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'noColor'"}}}}}}}}}}},
                "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": "NhanVien.Mức thành thạo"}}],
            "subTotals": props(rowSubtotals=False, columnSubtotals=False),
            "grid": props(gridVertical=True, gridVerticalColor=color("#FFFFFF"), gridHorizontal=True,
                          gridHorizontalColor=color("#FFFFFF"), rowPadding=2, textSize=9),
            "columnHeaders": props(fontColor=color(INK), backColor=color(PANEL), fontSize=9, wordWrap=True, alignment="Center"),
            "rowHeaders": props(fontColor=color(INK), fontSize=9, stepped=False)}
    p.add("matrix", (437, 160, 828, 316), "pivotTable",
          {"Rows": ["NhanVien[Nhân viên]"], "Columns": ["KyNang[Kỹ năng]"], "Values": ["NhanVien{Mức thành thạo}"]},
          heat, container("Bảng nhân viên - kỹ năng dự án cần",
                          "Mức thành thạo từ 1 (mới bắt đầu) đến 5 (hướng dẫn được người khác); ô trống: chưa biết. "
                          "Kỹ năng không ai biết thì không có cột"))
    return p


def recommendation_page():
    p = Page("recommend", "4. Khuyến nghị", "Khuyến nghị kỹ năng - Quý 1/2027 (công ty giả lập)")
    p.slicer("scenario", (620, 6, 260, 54), "KichBan[Kịch bản]", "Kịch bản", default=SCENARIO["S1"], sync="scenario")
    p.slicer("scope", (890, 6, 165, 54), "KhuyenNghi[Phạm vi]", "Phạm vi", default="Dự án cần")
    p.slicer("category", (1065, 6, 200, 54), "KyNang[Nhóm kỹ năng]", "Nhóm kỹ năng")
    cards = [p.card(f"card{i}", (15 + i * 210, 76, 200, 72), f"KhuyenNghi{{{m}}}", title, accent) for i, (m, title, accent) in enumerate([
        ("Tuyển mới", "Kỹ năng cần tuyển", NAVY), ("Đào tạo nội bộ", "Kỹ năng cần đào tạo", NAVY),
        ("Đào tạo và tuyển", "Vừa đào tạo vừa tuyển", NAVY), ("Đủ người", "Đã đủ người", NAVY),
        ("Theo dõi", "Theo dõi (chưa có dự án)", NAVY), ("Cần thận trọng", "Khuyến nghị cần thận trọng", "#A35F00")])]
    table = p.table("table", (15, 160, 715, 545), [("KhuyenNghi[Kỹ năng]", "Kỹ năng"), ("KhuyenNghi[Khuyến nghị]", "Khuyến nghị"),
                                                 ("KhuyenNghi{Ưu tiên}", "Ưu tiên"), ("KhuyenNghi[Lý do]", "Lý do"),
                                                 ("KhuyenNghi[Thận trọng]", "Thận trọng")],
                    "Bảng khuyến nghị theo kỹ năng", "Bấm vào một dòng để xem giải thích", sort="KhuyenNghi{Ưu tiên}",
                    widths=[115, 160, 62, 282, 62])
    p.card("skill", (742, 160, 523, 72), "KhuyenNghi{Kỹ năng đang xem}", "Giải thích cho kỹ năng được chọn", size=14)
    p.table("explain", (742, 240, 523, 465), [("MucGiaiThich[Mục]", "Mục"), ("KhuyenNghi{Nội dung}", "Nội dung")], None,
            widths=[140, 355])
    p.no_filter = [(table, c) for c in cards]
    return p


# --------------------------------------------------------------------------- #
# Write the project
# --------------------------------------------------------------------------- #
def write_json(obj, *parts):
    path = os.path.join(OUT, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)


def write_project(tables, pages):
    report, model = f"{NAME}.Report", f"{NAME}.SemanticModel"
    for folder in (report, model, "tables"):
        shutil.rmtree(os.path.join(OUT, folder), ignore_errors=True)
    os.makedirs(os.path.join(OUT, "tables"))
    for name, table in tables.items():
        table.to_csv(os.path.join(OUT, "tables", f"{name}.csv"), index=False, encoding="utf-8")
    write_json({"$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
                "artifacts": [{"report": {"path": report}}], "settings": {"enableAutoRecovery": True}}, f"{NAME}.pbip")
    write_json({"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
                "version": "4.2", "settings": {}}, model, "definition.pbism")
    write_json(semantic_model(tables), model, "model.bim")
    write_json({"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
                "version": "4.0", "datasetReference": {"byPath": {"path": f"../{model}"}}}, report, "definition.pbir")
    write_json({"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"}, report, "definition", "version.json")
    write_json({"$schema": f"{SCHEMA}/report/3.0.0/schema.json",
                "themeCollection": {"baseTheme": {"name": "CY25SU11", "type": "SharedResources",
                                                  "reportVersionAtImport": {"visual": "2.4.0", "report": "3.0.0", "page": "2.3.0"}}},
                "objects": {"outspacePane": props(expanded=False, visible=False)},
                "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                             "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True, "useEnhancedTooltips": True}},
               report, "definition", "report.json")
    write_json({"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json", "pageOrder": [p.code for p in pages], "activePageName": pages[0].code},
               report, "definition", "pages", "pages.json")
    for p in pages:
        page = {"$schema": f"{SCHEMA}/page/2.0.0/schema.json", "name": p.code, "displayName": p.title, "displayOption": "FitToPage",
                "height": 720, "width": 1280,
                "objects": {"background": props(color=color("#FFFFFF"), transparency=0)}}
        if p.no_filter:
            page["visualInteractions"] = [{"source": a, "target": b, "type": "NoFilter"} for a, b in p.no_filter]
        write_json(page, report, "definition", "pages", p.code, "page.json")
        for v in p.visuals:
            write_json(v, report, "definition", "pages", p.code, "visuals", v["name"], "visual.json")


def main():
    source = os.path.join(DATA_DIR, "results", "power_bi")
    if not os.path.exists(os.path.join(source, "pbi_recommendations.csv")):
        raise SystemExit("Run python src/pipeline.py run power_bi first.")
    tables = build_tables(source, f"posting_skills_{MAIN_CONFIG}.csv")
    trends = pd.read_csv(os.path.join(source, "trends.csv"), encoding="utf-8-sig")
    pages = [market_page(trends.n_postings_h1.iloc[0], trends.n_postings_h2.iloc[0], (trends.trend != "unclear").sum()), gap_page(), staff_page(), recommendation_page()]
    write_project(tables, pages)
    print(f"{len(tables)} tables, {len(pages)} pages, {sum(len(p.visuals) for p in pages)} visuals -> {os.path.join(OUT, NAME + '.pbip')}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
