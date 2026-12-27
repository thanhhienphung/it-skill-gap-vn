# Dữ liệu

[English](README.md) | **Tiếng Việt**

Kho mã chỉ công bố ba tệp trong thư mục này: tệp hướng dẫn này, bản tiếng Anh của nó và [`raw_index.csv`](raw_index.csv). Nội dung tin tuyển dụng thuộc về các trang tuyển dụng và nhà tuyển dụng nên không được công bố. Dự án chỉ công bố danh mục bản ghi và số liệu tổng hợp.

Mọi chương trình đọc thư mục dữ liệu tin tuyển dụng từ biến môi trường `KLTN_DATA`. Nếu không đặt, mặc định là `data/job_postings_2026/`.

## Cấu trúc

```
data/
├── README.md
├── raw_index.csv                          Danh mục 20.988 bản ghi thô: nguồn, mã tin, URL,
│                                          ngày đăng, thời điểm thu thập, công cụ
├── job_postings_2026/
│   ├── raw/                               Bước 1: tin thô theo nguồn, mỗi dòng một tin (JSONL)
│   ├── raw_csv/                           Bản CSV của raw/ để xem nhanh
│   ├── linkedin_browser_export/           Tin LinkedIn lưu từ trình duyệt, trước khi chuyển đổi
│   ├── state/                             Hàng đợi, nhật ký truy cập, tiến độ thu thập
│   ├── evidence/                          Bản lưu robots.txt của từng trang tại thời điểm thu thập
│   ├── pilot_run/                         Lần chạy thử ngày 13/12/2026 (4 trang)
│   ├── processed/                         Bước 2 và 3: tin IT năm 2026 đã làm sạch, thống kê, báo cáo chất lượng
│   ├── evaluation/                        Bước 4: dev_2026, test_2026 (đã khóa), tệp Label Studio
│   ├── skills/
│   │   ├── predictions/<split>/           Bước 5 và 8: dự đoán của Qwen3-8B, PhoBERT và EXP01 đến EXP07
│   │   ├── gold/                          Bước 6: đáp án của bộ kiểm thử
│   │   ├── review/                        Bước 7: tên kỹ năng mới và quyết định duyệt
│   │   ├── models/                        Mô hình PhoBERT đã huấn luyện và điểm đối chiếu ICAIN
│   │   ├── skill_dictionary_v2.json       Từ điển kỹ năng sau khi duyệt
│   │   └── posting_skills_<config>.csv    Bước 9: kỹ năng của từng tin
│   ├── results/                           Bước 8 và 10 đến 12: điểm, khoảng cách, xu hướng, khuyến nghị
│   │   └── power_bi/                      Bảng nạp vào Power BI, kèm data_dictionary.md
│   └── dashboard/                         Bước 13: dashboard Power BI (dự án .pbip và tệp .pbix)
├── github_innovation_graph/               developers.csv, languages.csv, topics.csv (nguồn cung kỹ năng)
├── icain/                                 Bộ đánh giá ICAIN: gold/, predictions/, it_subset.jsonl
└── backups/                               Bản sao lưu trước các lần chạy lại lớn (chỉ ở máy)
```

Email, số điện thoại và dòng liên hệ trong nội dung tin được thay bằng `[EMAIL]`, `[TEL]` và `[CONTACT INFO WAS REMOVED]` trước khi lưu.

## Đồng bộ với Google Drive

Bước 5 chạy trên Google Colab. Kho được nhân bản tại `MyDrive/KLTN/it-skill-gap-vn/` với cùng cấu trúc. Drive giữ bản đầy đủ của dữ liệu và kết quả:

| Đường dẫn trong kho | Hướng đồng bộ | Ghi chú |
|---|---|---|
| `src/`, `configs/`, `notebooks/`, `docs/`, `requirements*.txt` | Máy lên Drive | Mã nguồn, cấu hình và tài liệu, giống GitHub |
| `data/icain/gold/` | Máy lên Drive | Dữ liệu huấn luyện PhoBERT |
| `data/job_postings_2026/evaluation/` | Máy lên Drive | Tập phát triển và bộ kiểm thử |
| `data/job_postings_2026/skills/predictions/` | Drive về máy | Dự đoán do Colab ghi ra |
| `data/job_postings_2026/skills/models/` | Chỉ trên Drive | Mô hình PhoBERT đã huấn luyện, mỗi seed vài trăm MB |
| `models/pretrained/` | Cùng một bản ở cả hai nơi | Trọng số Qwen3-8B (khoảng 16,4 GB) và PhoBERT-base-v2 |
| `data/job_postings_2026/raw/` | Máy lên Drive (bản nén) | Bản sao lưu nội bộ, không công khai. Cách ghép 5 phần: `HOW_TO_JOIN.md` |
| `data/job_postings_2026/processed/`, `results/`, `dashboard/` | Máy lên Drive | Dữ liệu sạch, bảng kết quả và dashboard Power BI (`.pbix`) |
| `data/github_innovation_graph/`, `data/icain/it_subset.jsonl`, `data/icain/predictions/` | Máy lên Drive | Trên Drive nằm ở `data/job_postings_2026/input_data/`. Chép về đúng đường dẫn này trước khi chạy bước 8 và 10 |

## Lấy lại dữ liệu

- **Tin tuyển dụng:** `raw_index.csv` cho biết nguồn, mã tin và URL của từng bản ghi. Chạy lại bước 1 theo [`docs/data_collection.vi.md`](../docs/data_collection.vi.md). Tin đăng thay đổi theo thời gian nên một số tin có thể không còn.
- **GitHub Innovation Graph:** tải `developers.csv`, `languages.csv` và `topics.csv` từ [github/innovationgraph](https://github.com/github/innovationgraph) vào `github_innovation_graph/`.
- **Bộ đánh giá ICAIN:** xây dựng từ bộ dữ liệu công khai [VietJobs](https://huggingface.co/datasets/dinhieufam/VietJobs).
