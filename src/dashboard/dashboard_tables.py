# -*- coding: utf-8 -*-
"""Vietnamese display tables of the Power BI dashboard, built from results/power_bi/.

No figure is computed again here. The tables only rename columns, translate labels and put the
explanation of each recommendation into five short texts. build_dashboard.py calls build_tables().
"""
import os
import re

import pandas as pd

CATEGORY = {"programming_language": "Ngôn ngữ lập trình", "framework_library": "Framework/thư viện",
            "database": "Cơ sở dữ liệu", "cloud_devops": "Cloud/DevOps", "tool_platform": "Công cụ/nền tảng",
            "ai_data_technology": "AI/dữ liệu"}
SOURCE = {"indeed": "Indeed", "topcv": "TopCV", "vietnamworks": "VietnamWorks", "itviec": "ITviec",
          "linkedin": "LinkedIn", "careerviet": "CareerViet", "123job": "123job", "glints": "Glints", "topdev": "TopDev"}
LEVEL = {"Intern/Fresher": (1, "Intern/Fresher"), "Junior": (2, "Junior"), "Middle": (3, "Middle"),
         "Senior": (4, "Senior"), "Lead/Manager": (5, "Lead/Manager"), "Unknown": (6, "Không rõ")}
PROVINCE = {"Ho Chi Minh City": "TP. Hồ Chí Minh", "Hanoi": "Hà Nội", "Da Nang": "Đà Nẵng", "Other province": "Tỉnh khác",
            "Multiple locations": "Nhiều nơi", "Remote": "Từ xa", "Unknown": "Không rõ"}
TREND = {"rising": "Tăng", "falling": "Giảm", "up": "Tăng", "down": "Giảm", "unclear": "Chưa rõ"}
SCENARIO = {"S1": "KB1. Mở mảng AI/dữ liệu", "S2": "KB2. Chuyển lên cloud gấp", "S3": "KB3. Công nghệ cũ giảm nhu cầu"}
RECOMMENDATION = {"Hire": "Tuyển", "Hire early": "Tuyển sớm", "Train": "Đào tạo", "Train + hire": "Đào tạo + tuyển",
                  "Hire (if not tight) / Hire early (if tight)": "Tuyển (tuyển sớm nếu căng)",
                  "Hire + long-term training": "Tuyển, kèm đào tạo dài hạn",
                  "Outsource + hire": "Thuê ngoài + tuyển", "Train + outsource + hire": "Đào tạo + thuê ngoài + tuyển",
                  "Outsource + hire + long-term training": "Thuê ngoài + tuyển, kèm đào tạo dài hạn", "Sufficient staff": "Đủ người",
                  "Monitor": "Theo dõi", "Not a priority": "Chưa ưu tiên"}
RULE = {"R1": "Đủ nhân viên đạt mức yêu cầu.", "R2": "Đào tạo kịp thời hạn và hợp lý hơn tuyển.",
        "R3": "Đào tạo kịp nhưng không rẻ hơn tuyển.", "R4": "Đào tạo không kịp thời hạn.",
        "R5": "Không còn ai đào tạo lên được, thị trường không căng.",
        "R6": "Không còn ai đào tạo lên được, thị trường căng.",
        "R9": "Tuyển không kịp thời hạn, cần thuê ngoài ngắn hạn.",
        "R7": "Chưa có dự án cần, nhu cầu thị trường đang tăng.",
        "R8": "Chưa có dự án cần, nhu cầu thị trường không tăng."}
VARIANT = {"market:method=rank_diff": "chỉ số theo hiệu thứ hạng", "market:method=log_ratio": "chỉ số theo log tỷ số",
           "market:threshold=20%": "ngưỡng căng 20%", "market:threshold=33%": "ngưỡng căng 33%",
           "market:source=topcv": "chỉ dùng TopCV", "market:source=no_indeed": "bỏ Indeed",
           "market:source=two_sources_github_period": "tin trùng kỳ với GitHub", "market:config=EXP01": "cấu hình EXP01",
           "company:training_cost×0.8": "chi phí đào tạo ×0,8", "company:training_cost×1.2": "chi phí đào tạo ×1,2",
           "company:training_months×0.75": "thời gian đào tạo ×0,75", "company:training_months×1.5": "thời gian đào tạo ×1,5",
           "company:training_time_share×2": "giờ học gấp đôi", "company:min_related_level=3": "nhận người mức 3 ở kỹ năng gần giống",
           "company:tight_cost_multiplier=1.15": "chi phí tuyển khi căng ×1,15",
           "company:tight_cost_multiplier=1.5": "chi phí tuyển khi căng ×1,5",
           "company:weight_internal": "tăng trọng số khoảng thiếu", "company:weight_tight": "tăng trọng số độ căng",
           "company:weight_trend": "tăng trọng số xu hướng"}
THRESHOLD = {"threshold=20%": "20%", "main": "25%", "threshold=33%": "33%"}
EXPLANATION_ITEMS = ["Quy tắc áp dụng", "Nhu cầu dự án và năng lực hiện có", "Thị trường và xu hướng",
                     "Giả định chi phí, thời gian", "Độ ổn định của khuyến nghị"]


def translate(value, mapping, what):
    """Return the Vietnamese label, or stop when a value has no translation."""
    if value not in mapping:
        raise SystemExit(f"No Vietnamese label for {what}: {value!r}. Add it to dashboard_tables.py.")
    return mapping[value]


def translate_recommendation(value):
    """Recommendations without supply data have the form 'A (if not tight) / B (if tight)'."""
    if value in RECOMMENDATION:
        return RECOMMENDATION[value]
    m = re.fullmatch(r"(.+) \(if not tight\) / (.+) \(if tight\)", value)
    if not m:
        raise SystemExit(f"No Vietnamese label for recommendation: {value!r}. Add it to dashboard_tables.py.")
    a, b = (translate(x, RECOMMENDATION, "recommendation") for x in m.groups())
    return f"{a} ({b[0].lower() + b[1:]} nếu căng)"


def number(value, digits=1):
    text = f"{value:,.{digits}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return text.rstrip("0").rstrip(",") if digits and "," in text else text


def signed(value, digits):
    return ("+" if value >= 0 else "−") + f"{abs(value):.{digits}f}".replace(".", ",")


def changes_by_skill(sensitivity):
    """{(scenario, skill): [(variant, new recommendation), ...]} from column skills_changed."""
    changes = {}
    for r in sensitivity[sensitivity.skills_changed.notna()].itertuples():
        for part in r.skills_changed.split("; "):
            skill, change = part.split(": ", 1)
            new = change.rsplit(" to ", 1)[1]
            changes.setdefault((r.scenario, skill), []).append(
                (translate(r.variant, VARIANT, "variant"), translate_recommendation(new)))
    return changes


def explanation(r, gap, changes, without_market, n_variants):
    """The five explanation texts of one recommendation."""
    project = r.type == "project_need"
    rule = " Hoặc: ".join(" ".join(f"{c}. {RULE[c]}" for c in re.findall(r"R\d", part)) for part in r.rule.split(" | "))
    if project:
        need = (f"Dự án cần {r.n_needed:.0f} người mức {r.required_level:.0f} trong {number(r.needed_in_months)} tháng. "
                f"Công ty có {r.n_qualified:.0f} người đạt mức, thiếu {r.n_short:.0f}.")
        if r.n_short:
            need += f" Đào tạo {r.n_trained:.0f}, tuyển {r.n_hired:.0f}."
    else:
        need = "Chưa có dự án nào của kịch bản này cần kỹ năng này."
    if r.skill in gap.index:
        g = gap.loc[r.skill]
        market = f"{'Căng' if g.tight else 'Không căng'} (chỉ số khoảng cách {signed(g.gap_index, 3)})."
    else:
        market = "Không có dữ liệu cung nên chưa biết có căng hay không."
    market += {"rising": " Nhu cầu đang tăng.", "falling": " Nhu cầu đang giảm."}.get(r.trend, " Xu hướng nhu cầu chưa rõ.")
    if not project:
        return rule, need, market, "Không áp dụng vì chưa cần tuyển hay đào tạo.", "Chỉ kiểm tra với kỹ năng dự án cần."
    cost = f"Tuyển: {number(r.hiring_months)} tháng, {number(r.hiring_cost_per_person / 1e6)} triệu đồng/người."
    if pd.notna(r.training_months):
        cost = (f"Đào tạo: {number(r.training_months)} tháng, {number(r.training_cost_per_person / 1e6)} triệu đồng/người. "
                + cost)
    changed = changes.get((r.scenario, r.skill), [])
    stable = f"Giữ nguyên ở {n_variants - len(changed)}/{n_variants} cách tính thử."
    if changed:
        by_new = {}
        for variant, new in changed:
            by_new.setdefault(new, []).append(variant)
        stable += " Đổi thành " + "; ".join(f"“{new}” khi {', '.join(v)}" for new, v in by_new.items()) + "."
    if (r.scenario, r.skill) in without_market:
        stable += f" Nếu không dùng số liệu thị trường: “{without_market[(r.scenario, r.skill)]}”."
    return rule, need, market, cost, stable


def build_tables(source_dir, main_skills_file):
    """Return {table name: DataFrame} for the semantic model."""
    def read(name):
        return pd.read_csv(os.path.join(source_dir, name), encoding="utf-8-sig", low_memory=False)

    postings, pairs, demand, trends = read("postings.csv"), read(main_skills_file), read("demand.csv"), read("trends.csv")
    same_period, gap_all = read("same_period_comparison.csv"), read("skill_gap.csv")
    employees, reskilling = read("pbi_employee_skills.csv"), read("pbi_reskilling.csv")
    recs, sensitivity, value = read("pbi_recommendations.csv"), read("pbi_recommendation_sensitivity.csv"), read("market_data_value.csv")
    recs = recs[recs.with_market].copy()
    reskilling = reskilling[reskilling.with_market]
    tables = {}

    # Power BI compares text without case, so spellings such as "Draw.io" and "draw.io" must become one skill.
    canonical = {}
    for skill in demand.sort_values("n_postings", ascending=False).skill:
        canonical.setdefault(skill.lower(), skill)
    pairs = pairs.assign(skill=[canonical[s.lower()] for s in pairs.skill]).drop_duplicates(["id", "skill"])
    demand, trends, same_period = (t[[canonical.get(s.lower(), s) == s for s in t.skill]] for t in (demand, trends, same_period))

    months = postings.month.str.split("-")
    tables["TinTuyenDung"] = pd.DataFrame({
        "Mã tin": postings.id, "Nguồn": [translate(s, SOURCE, "source") for s in postings.source],
        "Tháng": months.str[1] + "/" + months.str[0], "Thứ tự tháng": months.str[0].astype(int) * 100 + months.str[1].astype(int),
        "Cấp bậc": [translate(s, LEVEL, "seniority")[1] for s in postings.seniority],
        "Thứ tự cấp bậc": [translate(s, LEVEL, "seniority")[0] for s in postings.seniority],
        "Địa điểm": [translate(p, PROVINCE, "province") for p in postings.province]})
    tables["TinKyNang"] = pd.DataFrame({"Mã tin": pairs.id, "Kỹ năng": pairs.skill})

    category = demand.set_index("skill").category.to_dict()
    category.update({s: c for s, c in zip(recs.skill, recs.category) if s not in category})
    half, year = trends.set_index("skill"), same_period.set_index("skill")
    rows = []
    for skill in sorted(set(category) | set(employees.skill)):
        h = half.loc[skill] if skill in half.index else None
        y = year.loc[skill] if skill in year.index else None
        row = {"Kỹ năng": skill, "Nhóm kỹ năng": CATEGORY.get(category.get(skill), "Chưa phân nhóm")}
        for source, before, after, trend in ((h, "Nửa đầu 2026", "Nửa cuối 2026", "Xu hướng nửa năm"),
                                             (y, "Năm 2025", "Năm 2026", "Xu hướng 2025-2026")):
            row[before] = source.share_before if source is not None else None
            row[after] = source.share_after if source is not None else None
            row[trend] = TREND[source.trend] if source is not None else "Chưa rõ"
        if h is None or pd.isna(h.p_adjusted):
            row["Xu hướng nửa năm"] = "Ít tin"  # fewer than 30 postings, not tested
        rows.append(row)
    tables["KyNang"] = pd.DataFrame(rows)

    gap = gap_all[gap_all.variant.isin(THRESHOLD)]
    tables["KhoangCach"] = pd.DataFrame({
        "Kỹ năng": gap.skill, "Nhóm so sánh": gap.github_table.map({"languages": "Ngôn ngữ lập trình", "topics": "Chủ đề"}),
        "Ngưỡng căng": gap.variant.map(THRESHOLD), "Tỷ lệ cầu": gap.demand_share, "Tỷ lệ cung": gap.supply_share,
        "Chỉ số": gap.gap_index, "Hạng": gap["rank"], "Trạng thái": gap.tight.map({True: "Căng", False: "Không căng"}),
        "Tài khoản GitHub": gap.developers.astype(int)})
    tables["NhanVien"] = pd.DataFrame({"Mã nhân viên": employees.employee_id, "Nhóm": employees.team,
                                       "Nhân viên": employees.team + " - " + employees.employee_id,
                                       "Kỹ năng": employees.skill, "Mức": employees.level})
    tables["KichBan"] = pd.DataFrame({"Mã kịch bản": list(SCENARIO), "Kịch bản": list(SCENARIO.values())})

    main_gap = gap_all[gap_all.variant == "main"].set_index("skill")
    changes = changes_by_skill(sensitivity)
    without = {(r.scenario, r.skill): translate_recommendation(r.without_market)
               for r in value[value.changed].itertuples()}
    rows = []
    for r in recs.itertuples():
        project = r.type == "project_need"
        texts = explanation(r, main_gap, changes, without, sensitivity.variant.nunique())
        tight = "không rõ cung" if r.skill not in main_gap.index else "căng" if main_gap.tight[r.skill] else "không căng"
        reason = (f"Thiếu {r.n_short:.0f}/{r.n_needed:.0f}; " if project else "") + f"{tight}; xu hướng {TREND[r.trend].lower()}"
        rows.append({
            "Mã kịch bản": r.scenario, "Kỹ năng": r.skill, "Phạm vi": "Dự án cần" if project else "Thị trường cần",
            "Khuyến nghị": translate_recommendation(r.recommendation), "Điểm ưu tiên": r.priority_score,
            "Lý do": reason[0].upper() + reason[1:], "Cần": r.n_needed, "Mức yêu cầu": r.required_level,
            "Đạt mức": r.n_qualified, "Thiếu": r.n_short, "Đào tạo": r.n_trained, "Tuyển": r.n_hired,
            "Thận trọng": "Có" if project and pd.notna(r.caution) else "Không",
            **dict(zip(EXPLANATION_ITEMS, texts))})
    tables["KhuyenNghi"] = pd.DataFrame(rows)
    tables["ChuyenDoi"] = pd.DataFrame({
        "Mã kịch bản": reskilling.scenario, "Kỹ năng dư": reskilling.surplus_skill, "Số người dư": reskilling.headcount,
        "Chuyển sang": reskilling.target_skill, "Điểm ưu tiên": reskilling.target_priority_score})
    tables["MucGiaiThich"] = pd.DataFrame({"Thứ tự": range(1, 6), "Mục": EXPLANATION_ITEMS})
    return tables
