# Phân tích khoảng cách kỹ năng IT từ tin tuyển dụng tiếng Việt

**An NLP-Based Skill Gap Analytics and Decision Support Framework for Recruitment and Workforce Training in Software Companies**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.12%2B-blue.svg)
![Status](https://img.shields.io/badge/Status-Research-informational.svg)

[English](README.md) | **Tiếng Việt**

Kho mã của đề án tốt nghiệp thạc sĩ *"Ứng dụng xử lý ngôn ngữ tự nhiên và phân tích khoảng cách kỹ năng công nghệ thông tin nhằm hỗ trợ ra quyết định tuyển dụng và đào tạo tại doanh nghiệp phần mềm"*, ngành Công nghệ Thiết kế Thông tin và Truyền thông (hướng ứng dụng, mã 8340405), Trường Đại học Kinh tế TP. Hồ Chí Minh (UEH). Dự án biến tin tuyển dụng IT tiếng Việt thành căn cứ cho một quyết định: với mỗi kỹ năng doanh nghiệp phần mềm cần, nên **tuyển** người mới hay **đào tạo** nhân viên hiện có?

---

## Mục lục

- [Tổng quan](#tổng-quan)
- [Bài báo liên quan](#bài-báo-liên-quan)
- [Thuật ngữ chính](#thuật-ngữ-chính)
- [Nguồn dữ liệu](#nguồn-dữ-liệu)
- [Quy trình](#quy-trình)
- [Cấu trúc kho mã](#cấu-trúc-kho-mã)
- [Lưu trữ: GitHub, máy cục bộ và Google Drive](#lưu-trữ-github-máy-cục-bộ-và-google-drive)
- [Bắt đầu](#bắt-đầu)
- [Chạy quy trình](#chạy-quy-trình)
- [Bước 5: mô hình trích xuất kỹ năng](#bước-5-mô-hình-trích-xuất-kỹ-năng)
- [Tài liệu](#tài-liệu)
- [Khả năng tái lập](#khả-năng-tái-lập)
- [Đạo đức dữ liệu](#đạo-đức-dữ-liệu)
- [Đóng góp](#đóng-góp)
- [Giấy phép](#giấy-phép)
- [Trích dẫn](#trích-dẫn)

## Tổng quan

Doanh nghiệp phần mềm thường phải chọn giữa tuyển và đào tạo mà không có số liệu thị trường. Dự án tạo ra số liệu đó từ tin tuyển dụng qua năm giai đoạn:

1. **Thu thập** tin tuyển dụng IT đăng tại Việt Nam năm 2026 từ mười trang tuyển dụng, tuân thủ `robots.txt` và giới hạn tốc độ truy cập.
2. **Làm sạch**: giữ tin IT, gom tin trùng giữa các trang, xóa thông tin liên hệ, chuẩn hóa cấp bậc và tỉnh/thành.
3. **Trích xuất kỹ năng** từ từng tin. Phương pháp chính kết hợp từ điển kỹ năng, mô hình ngôn ngữ lớn Qwen3-8B và các quy tắc lọc, được so sánh với mô hình PhoBERT trên một bộ kiểm thử đã khóa.
4. **Đo khoảng cách kỹ năng**: cầu lấy từ tin tuyển dụng, cung lấy từ GitHub Innovation Graph. Phân tích có thêm xu hướng theo tháng, so sánh cùng kỳ với năm 2025 và phân tích độ nhạy.
5. **Khuyến nghị** tuyển hay đào tạo cho một công ty phần mềm gia công giả lập theo ba kịch bản, xuất bảng dữ liệu cho dashboard Power BI.

| Hạng mục | Giá trị |
|---|---:|
| Bản ghi tin tuyển dụng thô | 20.988 |
| Tin IT năm 2026 sau làm sạch | 4.907 |
| Kỹ năng trong từ điển gốc (6 nhóm) | 202 |
| Bộ kiểm thử đã khóa | 100 tin |
| Cấu hình trích xuất được so sánh | EXP01 đến EXP07 |
| Kịch bản khuyến nghị | 3 |

Phần trích xuất kỹ năng kế thừa bài báo khoa học đã qua phản biện mà tác giả đề án là đồng tác giả (xem [Bài báo liên quan](#bài-báo-liên-quan)).

## Bài báo liên quan

> **Benchmarking IT Skill Extraction from Vietnamese Job Postings: A Comparative Study of Rule-Based, Large Language Models, and PhoBERT**  
> Q. H. Nguyen và Thi Thanh Hien Phung  
> Hội nghị quốc tế về Trí tuệ nhân tạo và Mạng (**ICAIN-2026**), ngày 26 đến 28/11/2026.  
> Đơn vị tổ chức: BITS Pilani, Dubai Campus (UAE), phối hợp với Indian Institute of Information Technology, Allahabad (Ấn Độ) và Universal Inovators (Ấn Độ).  
> Kỷ yếu: Springer, Lecture Notes in Networks and Systems (sắp xuất bản).  
> [Chứng nhận báo cáo (PDF)](https://thanhhienphung.github.io/cv/assets/docs/ICAIN-2026-Certificate.pdf)

Bài báo xây dựng bộ kiểm thử gồm 286 tin tuyển dụng IT tiếng Việt đã gán nhãn và từ điển 202 kỹ năng, rồi so sánh ba cách tìm kỹ năng trong tin: quy tắc kết hợp từ điển, mô hình ngôn ngữ lớn (Qwen3-8B) và mô hình tiếng Việt được huấn luyện thêm (PhoBERT). Kho mã này dùng lại bộ đánh giá đó với cùng cấu hình mô hình, rồi đi tiếp: áp dụng phương pháp tốt nhất cho 4.907 tin tuyển dụng năm 2026 và chuyển kết quả thành quyết định tuyển dụng hay đào tạo.

## Thuật ngữ chính

| Thuật ngữ | Ý nghĩa trong dự án |
|---|---|
| Cầu | Tỷ lệ tin IT năm 2026 có nhắc tới một kỹ năng |
| Cung | Tỷ lệ lập trình viên GitHub tại Việt Nam dùng một ngôn ngữ hoặc chủ đề (GitHub Innovation Graph) |
| Chỉ số khoảng cách | Tỷ lệ cầu trừ tỷ lệ cung. Kỹ năng được xem là **căng** khi thuộc nhóm 25% chỉ số cao nhất và chỉ số dương |
| Tập phát triển | Tin IT tháng 1 đến tháng 8/2026. Từ điển và quy tắc chỉ được điều chỉnh trên tập này |
| Bộ kiểm thử | 100 tin tháng 9 đến tháng 12/2026, khóa bằng mã SHA-256 và chỉ dùng một lần để chấm điểm cuối |
| Cấu hình (EXP01 đến EXP07) | Một cách trích xuất kỹ năng, từ chỉ dùng từ điển (EXP01) đến phương pháp lai đầy đủ (EXP07) |
| Bộ đánh giá ICAIN | 286 tin tiếng Việt đã gán nhãn và từ điển 202 kỹ năng của bài báo ICAIN 2026 |
| Công ty giả lập | Công ty gia công giả định có 78 nhân viên. Mọi chi phí và thời gian là giả định |
| Đáp án (gold labels) | Các kỹ năng đúng trong mỗi tin của bộ kiểm thử, do người gán. Kết quả của mô hình được so với đáp án này |
| Zero-shot | Mô hình chỉ nhận hướng dẫn, không có ví dụ huấn luyện |
| Huấn luyện thêm (fine-tuning) | Huấn luyện tiếp một mô hình có sẵn trên dữ liệu đã gán nhãn cho một việc cụ thể |
| Điểm F1 | Một con số từ 0 đến 1, kết hợp tỷ lệ kỹ năng tìm ra là đúng (precision) và tỷ lệ kỹ năng đúng được tìm ra (recall). Càng cao càng tốt |
| Khoảng tin cậy bootstrap | Khoảng giá trị của một điểm số, tính bằng cách chấm lại trên nhiều mẫu lấy ngẫu nhiên từ bộ kiểm thử. Cho biết điểm có thể dao động bao nhiêu do ngẫu nhiên |
| Phân tích độ nhạy | Chạy lại phân tích khoảng cách với cách đặt khác để kiểm tra kết quả chính không đổi |
| Seed | Số cố định cho các bước ngẫu nhiên, để mỗi lần chạy cho cùng kết quả |

## Nguồn dữ liệu

Tin tuyển dụng được thu thập trong hai ngày 14/12/2026 và 15/12/2026 bằng hai công cụ:

- **Crawler của dự án** (`src/collection/crawl.py`, viết bằng `requests` và `BeautifulSoup`): đọc dữ liệu có cấu trúc `JobPosting` (schema.org) trên trang tin. Hàng đợi lấy từ danh sách tin, sitemap hoặc mẫu ngẫu nhiên theo dải mã tin.
- **Thư viện [JobSpy](https://github.com/speedyapply/JobSpy)** (`python-jobspy`, gọi trong `src/collection/jobspy_collect.py`): tìm theo 37 từ khóa IT tiếng Anh và tiếng Việt, địa điểm Việt Nam.

| Nguồn | Công cụ | Cách lập hàng đợi | Bản ghi thô | Tin IT 2026 sau làm sạch |
|---|---|---|---:|---:|
| [TopCV](https://www.topcv.vn) | Crawler | Lấy mẫu ngẫu nhiên 8% dải mã tin trong năm | 1.362 | 659 |
| [CareerViet](https://careerviet.vn) | Crawler | Lấy mẫu ngẫu nhiên 10% dải mã tin trong năm | 5.286 | 247 |
| [ITviec](https://itviec.com) | Crawler | Danh sách tin đang đăng | 475 | 465 |
| [TopDev](https://topdev.vn) | Crawler | Danh sách tin đang đăng | 1.954 | 123 |
| [VietnamWorks](https://www.vietnamworks.com) | Crawler | Sitemap, lọc theo tên tin IT | 1.457 | 571 |
| [Glints](https://glints.com/vn) | Crawler | Sitemap, lọc theo tên tin IT | 887 | 170 |
| [123job](https://123job.vn) | Crawler | Danh sách tin | 547 | 240 |
| [CareerLink](https://www.careerlink.vn) | Crawler | Sitemap, lọc theo tên tin IT | 29 | 0 |
| [Indeed](https://vn.indeed.com) | JobSpy | 37 từ khóa | 8.546 | 2.183 |
| [LinkedIn](https://www.linkedin.com/jobs) | JobSpy và 59 tin lưu từ trình duyệt | 37 từ khóa | 445 | 249 |
| **Tổng** | | | **20.988** | **4.907** |

Từ 20.988 bản ghi thô, quy trình bỏ trùng mã tin (còn 20.985), giữ tin IT (5.176), giữ tin năm 2026 (5.097), rồi bỏ tin thiếu nội dung và gom tin trùng giữa các trang, còn **4.907 tin**. Tệp [`data/raw_index.csv`](data/raw_index.csv) liệt kê mọi bản ghi thô (nguồn, mã tin, URL, ngày đăng, thời điểm thu thập, công cụ) và không kèm nội dung tin.

Nguồn khác:

- **Cung kỹ năng:** [GitHub Innovation Graph](https://github.com/github/innovationgraph), số lập trình viên Việt Nam theo ngôn ngữ và chủ đề, quý 1 và quý 2/2026.
- **Bộ đánh giá ICAIN:** xây dựng từ bộ dữ liệu công khai [VietJobs](https://huggingface.co/datasets/dinhieufam/VietJobs). Tin IT năm 2025 của bộ này cũng được dùng để so sánh cùng kỳ.

Các trang không sử dụng: JobsGO và Vieclam24h chặn truy cập tự động, MyWork cấm toàn bộ trong `robots.txt`.

## Quy trình

```mermaid
flowchart LR
    A[1 Thu thập<br/>10 trang] --> B[2 Làm sạch<br/>và gom trùng]
    B --> C[3 Kiểm tra<br/>chất lượng]
    C --> D[4 Khóa<br/>bộ kiểm thử]
    D --> E1[5a Qwen3-8B]
    D --> E2[5b PhoBERT]
    E1 --> F[6 đến 8 Đáp án,<br/>duyệt, chấm điểm]
    E2 --> F
    F --> G[9 Trích xuất kỹ năng<br/>mọi tin]
    G --> H[10 Khoảng cách<br/>kỹ năng]
    H --> I[11 Khuyến nghị]
    I --> J[12 Bảng Power BI]
```

`src/pipeline.py` hiển thị trạng thái từng bước và chạy các bước tự động. Mỗi bước có một mã ngắn:

| Bước | Mã bước | Nội dung | Mã nguồn chính | Cách chạy |
|---|---|---|---|---|
| 1 | `collect` | Thu thập tin tuyển dụng thô | `collection/crawl.py`, `collection/jobspy_collect.py` | Chạy nền nhiều ngày |
| 2 | `clean` | Hợp nhất nguồn, làm sạch, giữ tin IT 2026, gom tin trùng | `processing/merge_clean.py` | Tự động |
| 3 | `quality_check` | Kiểm tra chất lượng dữ liệu theo ngưỡng định trước | `processing/quality_check.py` | Tự động |
| 4 | `lock_test_set` | Chọn và khóa bộ kiểm thử khoảng 100 tin | `processing/split_dataset.py` | Một lần, kèm `--confirm` |
| 5a | `qwen` | Trích xuất kỹ năng bằng Qwen3-8B (zero-shot) | `models/run_models.py` | GPU (Google Colab) |
| 5b | `phobert` | Huấn luyện PhoBERT và trích xuất kỹ năng | `models/run_models.py` | Nên dùng GPU, chạy được bằng CPU |
| 6 | `annotate` | Gán nhãn bộ kiểm thử và lập đáp án | `analysis/evaluate.py` | Thủ công (Label Studio) |
| 7a | `review_list` | Lập danh sách tên kỹ năng mới tìm thấy trên tập phát triển | `analysis/extract_skills.py` | Tự động |
| 7b | `review` | Duyệt từng tên kỹ năng mới là đúng hay sai | `skills/review/review_list.csv` | Thủ công |
| 8 | `evaluate` | Chấm điểm EXP01 đến EXP07, khoảng tin cậy bootstrap | `analysis/evaluate.py` | Tự động |
| 9 | `extract_all` | Trích xuất kỹ năng cho mọi tin | `analysis/extract_skills.py` | Tự động |
| 10 | `skill_gap` | Chỉ số khoảng cách, xu hướng, so cùng kỳ, độ nhạy | `analysis/skill_gap.py` | Tự động |
| 11 | `recommend` | Khuyến nghị tuyển hay đào tạo cho công ty giả lập | `analysis/recommend.py` | Tự động |
| 12 | `power_bi` | Bảng Power BI và từ điển dữ liệu | `pipeline.py` | Tự động |

Đường dẫn mã nguồn tính từ thư mục `src/`.

## Cấu trúc kho mã

```
it-skill-gap-vn/
├── README.md                     Giới thiệu dự án (tiếng Anh)
├── README.vi.md                  Giới thiệu dự án (tiếng Việt)
├── LICENSE
├── CITATION.cff
├── requirements.txt              Thư viện cho toàn bộ quy trình
├── requirements-gpu.txt          Thư viện bổ sung cho bước 5 (mô hình)
├── configs/                      Từ điển kỹ năng, bảng chuẩn hóa tên, cấu hình Label Studio,
│                                 bảng ghép GitHub, kỹ năng gần giống, công ty giả lập
├── src/
│   ├── pipeline.py               Xem trạng thái và chạy từng bước
│   ├── common.py                 Đường dẫn, đọc và ghi tệp, nạp tập dữ liệu
│   ├── icain_utils.py            Thư viện bộ đánh giá ICAIN: so khớp từ điển, nhãn BIO, chấm điểm
│   ├── collection/               Bước 1: crawler, JobSpy, đọc JobPosting, danh mục dữ liệu thô
│   ├── processing/               Bước 2 đến 4: hợp nhất, làm sạch, kiểm tra chất lượng, chia dữ liệu
│   ├── models/                   Bước 5: Qwen3-8B và PhoBERT
│   └── analysis/                 Bước 6 đến 11: trích xuất, chấm điểm, khoảng cách, khuyến nghị
├── notebooks/
│   ├── step5a_qwen3_colab.ipynb  Bước 5a trên Google Colab
│   └── step5b_phobert_colab.ipynb
│                                 Bước 5b trên Google Colab
├── docs/                         Hướng dẫn chi tiết bằng tiếng Anh và tiếng Việt (*.vi.md)
│   ├── data_collection.md        Bước 1 đến 4
│   ├── models.md                 Bước 5a và 5b
│   └── analysis.md               Bước 6 đến 12
├── data/
│   ├── README.md                 Cấu trúc dữ liệu và đồng bộ với Google Drive
│   └── raw_index.csv             Danh mục 20.988 bản ghi thô, không kèm nội dung tin
└── models/pretrained/            Trọng số mô hình (không đưa lên Git)
```

## Lưu trữ: GitHub, máy cục bộ và Google Drive

Máy cục bộ và Google Drive giữ **cùng một cấu trúc thư mục** với kho mã. Trên Drive, kho nằm tại `MyDrive/KLTN/it-skill-gap-vn/`.

| Thành phần | GitHub | Máy cục bộ | Google Drive |
|---|---|---|---|
| `src/`, `configs/`, `notebooks/`, `docs/`, `requirements*.txt` | Có | Có (bản chính) | Bản sao để chạy Colab |
| `data/raw_index.csv`, `data/README.md` | Có | Có | Có |
| `data/job_postings_2026/raw/` (tin thô) | Không | Có | Bản sao lưu dạng nén |
| `data/job_postings_2026/` (dữ liệu sạch, tập dữ liệu, kết quả) | Không | Có | Chỉ phần bước 5 cần |
| `data/icain/` (đáp án và dự đoán của bộ ICAIN) | Không | Có | Chỉ `gold/`, để huấn luyện PhoBERT |
| `data/github_innovation_graph/` | Không | Có | Không |
| `models/pretrained/` (trọng số Qwen3-8B và PhoBERT) | Không | Có | Có |

- **Máy cục bộ** giữ bản chính và chạy mọi bước trừ bước 5a.
- **Google Drive** giữ bản sao cho các notebook Colab ở bước 5. Colab ghi dự đoán vào `data/job_postings_2026/skills/predictions/`, sau đó chép về máy cục bộ.
- **GitHub** chỉ chứa mã nguồn, cấu hình, tài liệu và danh mục dữ liệu thô. `.gitignore` loại mọi thứ khác.

## Bắt đầu

**Yêu cầu:** Python 3.12 trở lên. Bước 1 đến 4 và bước 6 đến 12 chạy được trên mọi máy. Bước 5a cần GPU NVIDIA có khoảng 8 GB bộ nhớ trở lên, ví dụ GPU T4 miễn phí trên Google Colab.

```bash
git clone https://github.com/thanhhienphung/it-skill-gap-vn.git
cd it-skill-gap-vn
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux hoặc macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Để chạy bước 5 trên máy của bạn, cài [PyTorch](https://pytorch.org/get-started/locally/) trước, sau đó:

```bash
pip install -r requirements-gpu.txt
```

Quy trình không cần khóa API. Dữ liệu tin tuyển dụng không có trong Git (xem [Đạo đức dữ liệu](#đạo-đức-dữ-liệu)). [`data/README.vi.md`](data/README.vi.md) mô tả cấu trúc dữ liệu cần có và cách thu thập lại.

## Chạy quy trình

Mọi lệnh chạy từ thư mục gốc của kho.

```bash
python src/pipeline.py                             # xem trạng thái từng bước
python src/pipeline.py run clean                   # chạy một bước theo mã bước
python src/pipeline.py run auto                    # chạy các bước tự động đủ điều kiện, dừng ở bước thủ công
python src/pipeline.py run lock_test_set --confirm # khóa bộ kiểm thử (một lần)
python src/collection/build_raw_index.py           # lập lại data/raw_index.csv
```

Màn hình trạng thái ghi mỗi bước là `DONE` (xong), `ready` (sẵn sàng), `WAITING (manual)` (chờ người làm) hoặc `inputs missing` (thiếu đầu vào), kèm gợi ý cho bước thủ công.

| Biến môi trường | Ý nghĩa | Mặc định |
|---|---|---|
| `KLTN_DATA` | Thư mục dữ liệu tin tuyển dụng. Trỏ sang một bản sao để chạy thử an toàn | `data/job_postings_2026` |
| `KLTN_QWEN_DIR` | Trọng số Qwen3-8B | `models/pretrained/Qwen3-8B` |
| `KLTN_PHOBERT_DIR` | Trọng số PhoBERT-base-v2 | `models/pretrained/phobert-base-v2` |

Báo cáo, tên cột và các giá trị mã trong bảng kết quả viết bằng tiếng Anh. Danh sách bảng Power BI và các cột nằm trong `data/job_postings_2026/results/power_bi/data_dictionary.md`.

## Bước 5: mô hình trích xuất kỹ năng

Bước 5 gồm hai phần độc lập, mỗi phần một mô hình. Cả hai đọc cùng bộ kiểm thử và ghi vào `data/job_postings_2026/skills/predictions/`.

| | Bước 5a: Qwen3-8B | Bước 5b: PhoBERT |
|---|---|---|
| Phương pháp | Mô hình ngôn ngữ lớn, zero-shot (không huấn luyện) | Mô hình ngôn ngữ tiếng Việt, huấn luyện trên nhãn của bộ ICAIN |
| Cấu hình | EXP02 | EXP03 |
| Phần cứng | GPU NVIDIA khoảng 8 GB trở lên (Colab T4) | Nên dùng GPU, chạy được bằng CPU (chậm hơn) |
| Notebook | [`step5a_qwen3_colab.ipynb`](notebooks/step5a_qwen3_colab.ipynb) | [`step5b_phobert_colab.ipynb`](notebooks/step5b_phobert_colab.ipynb) |
| Trọng số | `models/pretrained/Qwen3-8B` | `models/pretrained/phobert-base-v2` |

**Trên Google Colab:** chép kho lên Google Drive với cùng cấu trúc thư mục, đặt trọng số vào `models/pretrained/`, mở notebook, chọn **Runtime > Change runtime type > T4 GPU** rồi chạy các ô từ trên xuống. Sau đó chép `data/job_postings_2026/skills/predictions/` về kho ở máy.

**Trên máy đã cài PyTorch:**

```bash
# Bước 5a: Qwen3-8B
python src/models/run_models.py check --model qwen       # kiểm tra đầu vào, trọng số, GPU (không chạy mô hình)
python src/models/run_models.py qwen --split test         # bộ kiểm thử
python src/models/run_models.py qwen --split dev          # tập phát triển (1.486 tin)

# Bước 5b: PhoBERT
python src/models/run_models.py check --model phobert    # kiểm tra đầu vào, trọng số, GPU hoặc CPU
python src/models/run_models.py phobert                  # huấn luyện 5 seed, dự đoán bộ kiểm thử
python src/models/run_models.py phobert-sliding          # dự đoán tin dài bằng cửa sổ trượt
```

Mọi lệnh chạy tiếp được sau khi bị ngắt. Tin đã có dự đoán và seed đã huấn luyện được bỏ qua.

## Tài liệu

| Hướng dẫn | Bước | Tiếng Anh |
|---|---|---|
| [Thu thập và chuẩn bị dữ liệu](docs/data_collection.vi.md) | 1 đến 4 | [English](docs/data_collection.md) |
| [Mô hình trích xuất kỹ năng](docs/models.vi.md) | 5a và 5b | [English](docs/models.md) |
| [Chấm điểm, khoảng cách kỹ năng và khuyến nghị](docs/analysis.vi.md) | 6 đến 12 | [English](docs/analysis.md) |
| [Cấu trúc dữ liệu và đồng bộ Google Drive](data/README.vi.md) | Tất cả | [English](data/README.md) |

## Khả năng tái lập

- **Mô hình cố định:** Qwen3-8B tại revision `b968826d9c46dd6066d109eabc6255188de91218`, nén 4-bit NF4, `temperature = 0`, tắt chế độ suy luận, tối đa 1.024 token đầu ra. Cấu hình này giữ đúng như bài báo ICAIN để kết quả so sánh được.
- **PhoBERT:** 8 epoch, learning rate 3e-5, batch 16, độ dài tối đa 256 token, 5 seed `[42, 13, 123, 7, 2024]`, có thêm chế độ cửa sổ trượt cho tin dài.
- **Chia dữ liệu theo thời gian:** tập phát triển gồm tin tháng 1 đến tháng 8/2026. Bộ kiểm thử gồm 100 tin tháng 9 đến tháng 12/2026, được khóa bằng mã SHA-256 và chỉ dùng cho lần chấm điểm cuối. Từ điển và quy tắc chỉ được điều chỉnh trên tập phát triển.
- **Ngẫu nhiên có kiểm soát:** mọi bước lấy mẫu dùng seed cố định trong mã nguồn (seed 2026 cho bộ kiểm thử, mẫu tập phát triển, bootstrap và công ty giả lập).
- **Thống kê:** khoảng tin cậy 95% bằng 1.000 mẫu bootstrap. Các cặp cấu hình được so sánh trên cùng các mẫu bootstrap.

## Đạo đức dữ liệu

- Chỉ thu thập tin tuyển dụng công khai. Crawler đọc và tuân thủ `robots.txt`, chạy một luồng với khoảng nghỉ ngẫu nhiên giữa các lần truy cập, và ghi rõ mục đích nghiên cứu trong User-Agent. Crawler không vượt các lớp chống truy cập tự động.
- Email, số điện thoại và dòng liên hệ của người tuyển dụng bị xóa **trước khi lưu**. Tên người liên hệ không được lưu.
- Nội dung tin tuyển dụng không được công bố trong kho này. Kho chỉ công bố danh mục bản ghi và số liệu tổng hợp.
- Công ty trong phần khuyến nghị là công ty giả lập. Mọi số liệu chi phí và thời gian trong `configs/simulated_company.json` là giả định.

## Đóng góp

Mọi báo lỗi, câu hỏi và bản sửa đều được hoan nghênh. Xem các bước và quy tắc trong [CONTRIBUTING.md](CONTRIBUTING.md), cách báo vấn đề bảo mật hoặc dữ liệu cá nhân trong [SECURITY.md](SECURITY.md), và quy tắc ứng xử trong [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Giấy phép

Mã nguồn được phát hành theo [Giấy phép MIT](LICENSE). Bạn được tự do sử dụng, sao chép, sửa đổi, hợp nhất, xuất bản, phân phối, cấp phép lại và bán bản sao của phần mềm, với điều kiện giữ nguyên thông báo bản quyền và nội dung giấy phép trong mọi bản sao hoặc phần đáng kể của phần mềm. Phần mềm được cung cấp "nguyên trạng", không kèm bất kỳ bảo đảm nào.

Giấy phép MIT chỉ áp dụng cho mã nguồn, cấu hình và tài liệu trong kho này. Dữ liệu, mô hình và thư viện bên thứ ba tuân theo điều khoản riêng:

- Bộ dữ liệu [VietJobs](https://huggingface.co/datasets/dinhieufam/VietJobs) (giấy phép MIT), nguồn của bộ đánh giá ICAIN.
- Mô hình [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B) và [PhoBERT-base-v2](https://huggingface.co/vinai/phobert-base-v2).
- Thư viện [JobSpy](https://github.com/speedyapply/JobSpy) và dữ liệu [GitHub Innovation Graph](https://github.com/github/innovationgraph).
- Nội dung tin tuyển dụng thuộc về các trang tuyển dụng và nhà tuyển dụng.

## Trích dẫn

Nếu sử dụng mã nguồn này trong nghiên cứu, vui lòng trích dẫn đề án:

```bibtex
@mastersthesis{phung2027skillgap,
  author = {Phùng Thị Thanh Hiền},
  title  = {Ứng dụng xử lý ngôn ngữ tự nhiên và phân tích khoảng cách kỹ năng công nghệ thông tin
            nhằm hỗ trợ ra quyết định tuyển dụng và đào tạo tại doanh nghiệp phần mềm},
  school = {Trường Đại học Kinh tế TP. Hồ Chí Minh (UEH)},
  type   = {Đề án tốt nghiệp thạc sĩ},
  year   = {2027}
}
```

Với bộ đánh giá trích xuất kỹ năng, vui lòng trích dẫn thêm bài báo:

```bibtex
@inproceedings{phung2026benchmarking,
  author    = {Nguyen, Q. H. and Phung, Thi Thanh Hien},
  title     = {Benchmarking IT Skill Extraction from Vietnamese Job Postings: A Comparative Study of Rule-Based, Large Language Models, and PhoBERT},
  booktitle = {International Conference on Artificial Intelligence and Networking (ICAIN-2026)},
  series    = {Lecture Notes in Networks and Systems},
  publisher = {Springer},
  note      = {To appear},
  address   = {BITS Pilani, Dubai Campus, UAE},
  month     = nov,
  year      = {2026}
}
```

Thông tin trích dẫn dạng máy đọc được nằm trong [`CITATION.cff`](CITATION.cff).
