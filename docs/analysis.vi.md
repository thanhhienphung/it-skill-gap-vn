# Chấm điểm, khoảng cách kỹ năng và khuyến nghị (bước 6 đến 13)

[English](analysis.md) | **Tiếng Việt**

Tài liệu này mô tả các bước sau khi đã chạy mô hình ở bước 5: lập đáp án, duyệt tên kỹ năng mới, chấm điểm, trích xuất kỹ năng cho mọi tin, phân tích khoảng cách kỹ năng, khuyến nghị và bảng Power BI. Bước 1 đến 4 nằm trong [`data_collection.vi.md`](data_collection.vi.md), bước 5a và 5b nằm trong [`models.vi.md`](models.vi.md). Mọi lệnh chạy từ thư mục gốc của kho.

Đầu ra được ghi vào thư mục dữ liệu `KLTN_DATA` (mặc định `data/job_postings_2026/`). `skills/` chứa dự đoán, đáp án, danh sách duyệt và kỹ năng của từng tin. `results/` chứa điểm, các bảng phân tích và bản tóm tắt dạng Markdown.

## Thành phần

| Tệp | Chức năng |
|---|---|
| `src/analysis/extract_skills.py` | Tạo các cấu hình EXP01 đến EXP07, lập danh sách tên kỹ năng mới cần duyệt, áp một cấu hình cho mọi tin |
| `src/analysis/evaluate.py` | Lập đáp án từ Label Studio, có thể đo độ đồng thuận nếu có hai người gán nhãn, chấm điểm các cấu hình kèm khoảng tin cậy bootstrap |
| `src/analysis/skill_gap.py` | Cầu, cung từ GitHub, chỉ số khoảng cách, xu hướng, so sánh cùng kỳ, phân tích độ nhạy |
| `src/analysis/recommend.py` | Khuyến nghị tuyển hay đào tạo cho công ty giả lập theo ba kịch bản |
| `src/analysis/extra_checks.py` | Kiểm tra bổ sung cho khuyến nghị và xu hướng, không bắt buộc. Kết quả chính không đổi |
| `src/dashboard/dashboard_tables.py` | Bảng hiển thị tiếng Việt cho dashboard |
| `src/dashboard/build_dashboard.py` | Mô hình dữ liệu và bốn trang của dashboard Power BI |
| `src/pipeline.py` | Trạng thái từng bước, chạy bước và xuất bảng Power BI |

## Các cấu hình trích xuất

| Cấu hình | Mô tả |
|---|---|
| EXP01 | Chỉ dùng từ điển gốc (202 kỹ năng của bộ đánh giá ICAIN) |
| EXP02 | Chỉ dùng Qwen3-8B |
| EXP03 | Chỉ dùng PhoBERT |
| EXP04 | Từ điển cộng mọi kỹ năng ngoài từ điển do Qwen3-8B trả về |
| EXP05 | EXP04, bỏ các kỹ năng không xuất hiện nguyên văn trong tin |
| EXP06 | EXP05 cộng kết quả duyệt (từ điển cập nhật và danh sách chặn). Tên chưa duyệt được giữ lại và đánh dấu |
| EXP06b | EXP06, bỏ các tên chưa duyệt |
| EXP07 | EXP06 cộng bốn quy tắc bổ sung cho nhóm AI và dữ liệu |

**Cấu hình chính** là cấu hình dùng cho phân tích khoảng cách kỹ năng, khuyến nghị và Power BI (bước 9 đến 13). Cấu hình này đặt ở biến `MAIN_CONFIG` trong `src/common.py` và là **EXP06**: trên bộ kiểm thử, EXP07 không cho điểm cao hơn EXP06, nên đề án giữ cấu hình đơn giản hơn.

## Các bước

| Bước | Mã bước | Lệnh | Cách chạy | Đầu ra chính |
|---|---|---|---|---|
| 6 | `annotate` | Rà soát nhãn gợi ý trên Label Studio, sau đó `evaluate.py gold --final` | Thủ công | `skills/gold/gold_2026.jsonl` |
| 7a | `review_list` | `extract_skills.py review-list` | Tự động | `skills/review/review_list.csv` |
| 7b | `review` | Điền cột `decision` trong danh sách duyệt | Thủ công | Danh sách đã duyệt |
| 8 | `evaluate` | `extract_skills.py build --split test`, sau đó `evaluate.py score --split test` | Tự động | `results/scores_test.md`, `results/config_comparison_test.csv` |
| 9 | `extract_all` | `extract_skills.py apply --config EXP06` (cấu hình chính) và `--config EXP01` | Tự động | `skills/posting_skills_<config>.csv` |
| 10 | `skill_gap` | `skill_gap.py` | Tự động | `results/skill_gap.csv`, `trends.csv`, `monthly_trends.csv`, `same_period_comparison.csv`, `gap_sensitivity.csv` |
| 11 | `recommend` | `recommend.py` | Tự động | `results/pbi_recommendations.csv` và các bảng `pbi_*.csv` khác |
| 12 | `power_bi` | `pipeline.py run power_bi` | Tự động | `results/power_bi/` kèm `data_dictionary.md` |
| 13 | `dashboard` | `build_dashboard.py` | Tự động | `dashboard/skill_gap_dashboard.pbip` |

Đường dẫn mã nguồn tính từ thư mục `src/`. Các bước tự động cũng chạy được bằng `python src/pipeline.py run <mã bước>`, hoặc chạy hết một lượt bằng `python src/pipeline.py run auto`.

## Bước 6: lập đáp án

Đáp án theo hướng dẫn gán nhãn của ICAIN: chỉ đánh dấu kỹ năng khi tin tuyển dụng nêu tên, giữ nguyên chữ trong tin và gán vào một trong sáu nhóm kỹ năng. Nhãn gợi ý do một mô hình ngôn ngữ khác tạo, không phải mô hình được chấm điểm. Tác giả đọc từng tin, rà soát nhãn gợi ý và chốt đáp án.

1. Ghi nhãn gợi ý cho từng tin của bộ kiểm thử vào `evaluation/suggestions/`, sau đó tạo tệp Label Studio có sẵn nhãn gợi ý:

   ```bash
   python src/processing/suggested_labels.py
   ```

   Lệnh này ghi ra `evaluation/label_studio_tasks_with_suggestions.json`. Mở tệp này trong Label Studio (giao diện trong `configs/labelstudio_config.xml`).
2. Rà soát từng tin qua hai lượt: đối chiếu từng kỹ năng gợi ý với hướng dẫn, rồi thêm, sửa hoặc bỏ nhãn.
3. Xuất nhãn cuối cùng và lập tệp đáp án:

   ```bash
   python src/analysis/evaluate.py gold --final final.json
   ```

   Lệnh này ghi `skills/gold/gold_2026.jsonl` (100 tin, 1.244 lượt kỹ năng). Sau đó bộ kiểm thử được khóa và chỉ dùng cho lần chấm điểm cuối.

Nếu có thêm một người gán nhãn độc lập trên văn bản gốc, lệnh `python src/analysis/evaluate.py gold --annotator1 a.json --annotator2 b.json` đo độ đồng thuận và liệt kê mọi chỗ khác nhau trong `skills/gold/disagreements.csv`.

## Bước 7: duyệt tên kỹ năng mới

```bash
python src/analysis/extract_skills.py review-list
```

Danh sách gồm các tên kỹ năng Qwen3-8B tìm được ngoài từ điển, **chỉ lấy từ tập phát triển**. Với mỗi tên, điền cột `decision` là `correct` (thêm vào từ điển) hoặc `wrong` (chặn). Có thể sửa tên chuẩn và nhóm ở cột `corrected_canonical` và `corrected_category`. Bộ kiểm thử không bao giờ được dùng để duyệt tên, viết quy tắc hay chỉnh từ điển.

## Bước 8: chấm điểm

```bash
python src/analysis/extract_skills.py build --split test
python src/analysis/evaluate.py score --split test --bootstrap 1000
```

Mỗi cấu hình có precision, recall, micro-F1 và macro-F1, kèm khoảng tin cậy 95% từ 1.000 mẫu bootstrap. Các cặp cấu hình được so sánh trên cùng các mẫu bootstrap. Tùy chọn `--provisional` chấm theo nhãn gợi ý chưa rà soát. Tệp kết quả của tùy chọn này có hậu tố `_provisional` và không dùng để báo cáo.

**Tránh nhầm tên kỹ năng với từ thông thường.** Bộ so khớp của ICAIN đọc chữ "c" trong "các" thành ngôn ngữ C, "khoa học máy tính" thành Machine Learning và "assembly line" thành ngôn ngữ Assembly. `src/analysis/name_matching.py` thêm các kiểm tra cho những tên này. Tùy chọn `--matching` chọn bộ so khớp:

| `--matching` | Dùng cho | Kết quả |
|---|---|---|
| `icain` (mặc định của `build`) | So sánh EXP01 đến EXP07, tái lập bài ICAIN | `results/scores_test.md` |
| `checked` (mặc định của `apply`) | Phân tích khoảng cách, khuyến nghị, Power BI | `results/scores_test_checked.md` |

```bash
python src/analysis/extract_skills.py build --split test --matching checked
python src/analysis/evaluate.py score --split test --matching checked
```

Micro-F1 của EXP06 tăng từ 0,755 lên 0,786. EXP01 trên 286 tin của ICAIN tăng từ 0,818 lên 0,857. Quy tắc được viết trên tập phát triển, sau lần chấm điểm đầu tiên.

**Đối chiếu với bài báo ICAIN:**

```bash
python src/analysis/extract_skills.py build --split icain
python src/analysis/evaluate.py score --split icain
```

EXP01 cho đúng micro-F1 của bài báo (0,818). Phần đối chiếu này cần `data/icain/gold/` và `data/icain/predictions/`, hai thư mục không có trong kho mã.

## Bước 10: khoảng cách kỹ năng

- **Cầu:** tỷ lệ tin IT năm 2026 có nhắc tới từng kỹ năng, trích xuất bằng cấu hình chính (EXP06, `--matching checked`). Qwen3-8B chưa chạy cho mọi tin, nên bước này chỉ dùng từ điển đã cập nhật sau khi duyệt.
- **Cung:** tỷ lệ lập trình viên GitHub tại Việt Nam dùng từng ngôn ngữ hoặc chủ đề, theo GitHub Innovation Graph (quý 1 và quý 2/2026). 50 trong 202 kỹ năng của từ điển ghép được với GitHub (29 ngôn ngữ và 21 chủ đề, xem `configs/github_skill_mapping.csv`).
- **Chỉ số khoảng cách:** tỷ lệ cầu trừ tỷ lệ cung, tính riêng cho ngôn ngữ và chủ đề. Kỹ năng được xem là **căng** khi thuộc nhóm 25% chỉ số cao nhất và chỉ số dương.
- **Xu hướng:** so nửa sau với nửa đầu năm 2026, kèm khoảng tin cậy 95% bằng bootstrap. Tin nửa đầu năm chủ yếu từ CareerViet, nửa sau chủ yếu từ TopCV, nên mức chênh được tính riêng trong từng trang rồi lấy trung bình theo trọng số Mantel-Haenszel. Kỹ năng có từ 30 tin trở lên được kiểm định bằng kiểm định Cochran-Mantel-Haenszel. Vì so nhiều kỹ năng cùng lúc, giá trị p được hiệu chỉnh theo Benjamini-Hochberg. Chỉ kết luận tăng hoặc giảm khi p sau hiệu chỉnh không quá 5%. Trong năm 2026, không kỹ năng nào đạt mức này.
- **So sánh cùng kỳ:** so tin TopCV tháng 7 đến tháng 10/2026 với tin IT năm 2025 của VietJobs (`data/icain/it_subset.jsonl`). Tin năm 2026 nhắc nhiều kỹ năng hơn, nên phép so dùng tỷ trọng của kỹ năng trong tổng số lượt kỹ năng và chỉ xét kỹ năng của từ điển gốc. Quy tắc hiệu chỉnh Benjamini-Hochberg cũng áp dụng ở đây.
- **Độ nhạy:** tính lại nhãn căng với công thức chỉ số, ngưỡng, nguồn và cấu hình khác.

## Bước 11: khuyến nghị

Với mỗi kỹ năng mà một kịch bản cần, công ty giả lập so số nhân viên đạt mức yêu cầu với số người cần, rồi áp quy tắc đầu tiên phù hợp:

| Quy tắc | Tình huống | Khuyến nghị (giá trị trong bảng) |
|---|---|---|
| R1 | Đủ nhân viên đạt mức yêu cầu | Sufficient staff (đủ người) |
| R2 | Đào tạo kịp, và rẻ hơn tuyển hoặc tuyển không kịp | Train (đào tạo), cộng tuyển nếu không đủ người để đào tạo |
| R3 | Đào tạo kịp nhưng không rẻ hơn | Hire (tuyển) |
| R4 | Đào tạo không kịp | Hire + long-term training (tuyển kèm đào tạo dài hạn) |
| R5 | Không còn ai đào tạo lên được, thị trường không căng | Hire (tuyển) |
| R6 | Không còn ai đào tạo lên được, thị trường căng | Hire early (tuyển sớm) |
| R7 | Chưa có dự án cần, nhu cầu đang tăng | Monitor (theo dõi) |
| R8 | Chưa có dự án cần, nhu cầu đi ngang hoặc giảm | Not a priority (chưa ưu tiên) |
| R9 | Thêm vào R2, R4, R5 hoặc R6 khi phải tuyển mà thời gian tuyển dài hơn thời hạn | Outsource + hire (thuê ngoài trước, rồi tuyển) |

Chi phí đào tạo gồm học phí và 25% lương tháng cho số giờ đi học. Chỉ người đạt từ mức 4 ở một kỹ năng gần giống mới được đào tạo chuyển sang.

Điểm ưu tiên chia đều trọng số (mỗi phần một phần ba) cho khoảng thiếu nội bộ, mức căng của thị trường và xu hướng. Kỹ năng không có số liệu cung được tính theo cả hai giả định căng và không căng. Nếu hai kết quả khác nhau, dòng đó được đánh dấu ở cột `caution`.

Trong một kịch bản, mỗi người chỉ được đào tạo cho một kỹ năng. Kỹ năng có điểm ưu tiên cao hơn chọn trước. Nếu bằng điểm thì ưu tiên kỹ năng cần sớm hơn, rồi đến thứ tự trong `configs/simulated_company.json`. Trong `pbi_recommendation_sensitivity.csv`, `share_same_recommendation` chỉ tính trên kỹ năng dự án cần (`n_project_skills`). Hệ số Spearman tính trên mọi kỹ năng trong danh sách (`n_skills`).

Ba kịch bản:

| Mã | Kịch bản |
|---|---|
| S1 | Mở mảng AI và dữ liệu: khách hàng mới cần đội AI và dữ liệu sau 6 tháng |
| S2 | Chuyển lên cloud gấp: cần kỹ năng cloud và DevOps trong 2 đến 3 tháng |
| S3 | Công nghệ cũ giảm nhu cầu: dư người .NET và PHP, trong khi dự án web mới vượt khả năng của nhóm Java và Frontend |

## Kiểm tra bổ sung (không bắt buộc)

Phần này cho biết kết quả chính đáng tin đến đâu. Chương trình đọc kết quả của bước 8 đến 11 và không thay đổi các kết quả đó.

```bash
python src/analysis/extra_checks.py
```

| Tệp trong `results/` | Trả lời câu hỏi |
|---|---|
| `extra_training_wage.csv` | Khuyến nghị có đổi không khi nhân viên dành nhiều giờ làm việc hơn để học? Kết quả chính dùng mức 25% |
| `extra_hiring_deadline.csv` | Kỹ năng nào tuyển lâu hơn thời hạn của dự án? |
| `extra_market_effect.csv` | Vì sao số liệu thị trường làm đổi khuyến nghị: thiếu dữ liệu cung, nhãn xu hướng hay nhãn căng? |
| `extra_trend_by_source.csv` | Xu hướng năm 2026 có còn không khi so riêng từng trang tuyển dụng? |
| `extra_2025_2026_mentions.csv` | Mức tăng từ 2025 đến 2026 có bao nhiêu phần do tin liệt kê nhiều kỹ năng hơn? |
| `extra_weighting.csv` | Điểm số và nhãn căng có đổi không khi đổi trọng số của trang tuyển dụng và công ty? |

Mức lương là giả định, đặt trong `configs/simulated_company.json`.

## Bước 12: bảng Power BI

```bash
python src/pipeline.py run power_bi
```

Các bảng trong `results/power_bi/` nạp thẳng được vào Power BI. Tệp `data_dictionary.md` trong cùng thư mục liệt kê mọi bảng và cột.

## Bước 13: dashboard Power BI

```bash
python src/pipeline.py run dashboard
```

Lệnh này ghi một dự án Power BI vào `data/job_postings_2026/dashboard/`. Cần có Power BI Desktop (miễn phí, chạy trên Windows).

1. Mở `skill_gap_dashboard.pbip`, chọn **Refresh now**.
2. Chọn **File > Save as**, chọn kiểu `.pbix`. Tệp này chứa sẵn dữ liệu và mở được trên mọi máy có Power BI Desktop.

| Trang | Câu hỏi được trả lời |
|---|---|
| 1. Thị trường | Thị trường cần kỹ năng nào, kỹ năng nào đang tăng? |
| 2. Khoảng cách cung cầu | Kỹ năng nào khó tuyển? Ngưỡng 20%, 25% hoặc 33% |
| 3. Năng lực nội bộ | Công ty giả lập có đủ người cho dự án không? |
| 4. Khuyến nghị | Nên tuyển hay đào tạo, và vì sao? Bấm vào một dòng để đọc giải thích |

Mọi con số do Python tính ở bước 9 đến 12. Dashboard chỉ lọc, đếm và hiển thị. Mỗi lần chạy, báo cáo được ghi lại từ đầu, nên hãy sửa bố cục trong `build_dashboard.py`. Lệnh này không đổi tệp `.pbix`: cần lưu lại tệp sau mỗi lần chạy. Power BI không phân biệt chữ hoa và chữ thường, nên "Draw.io" và "draw.io" là một kỹ năng trên dashboard (1.002 kỹ năng thay vì 1.003).

## Tệp cấu hình

| Tệp | Nội dung |
|---|---|
| `configs/skills_taxonomy.json` | Từ điển 202 kỹ năng, 6 nhóm, của bộ đánh giá ICAIN |
| `configs/normalization_map.json` | Bảng quy các cách viết khác về tên kỹ năng chuẩn |
| `configs/labelstudio_config.xml` | Giao diện gán nhãn Label Studio |
| `configs/github_skill_mapping.csv` | Bảng ghép kỹ năng trong từ điển với ngôn ngữ hoặc chủ đề GitHub |
| `configs/related_skills.csv` | 67 cặp kỹ năng gần giống, dùng khi xét đào tạo chuyển đổi |
| `configs/simulated_company.json` | Công ty giả lập 78 nhân viên: các nhóm, chi phí, thời gian, ba kịch bản. **Mọi số liệu là giả định** |
| `configs/simulated_employees.csv` | Kỹ năng và mức thành thạo của từng nhân viên, tạo một lần với seed 2026. Xóa tệp để tạo lại sau khi sửa `simulated_company.json` |
