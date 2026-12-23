# Thu thập và chuẩn bị dữ liệu (bước 1 đến 4)

[English](data_collection.md) | **Tiếng Việt**

Tài liệu này mô tả cách thu thập, làm sạch, kiểm tra và chia dữ liệu tin tuyển dụng. Bước 5a và 5b nằm trong [`models.vi.md`](models.vi.md), bước 6 đến 12 nằm trong [`analysis.vi.md`](analysis.vi.md). Mọi lệnh chạy từ thư mục gốc của kho.

## Thành phần

| Tệp | Chức năng |
|---|---|
| `src/pipeline.py` | Xem trạng thái từng bước và chạy bước theo mã bước |
| `src/collection/crawl.py` | Crawler cho TopCV, CareerViet, ITviec, TopDev, CareerLink, VietnamWorks, Glints và 123job |
| `src/collection/jobposting.py` | Đọc dữ liệu có cấu trúc `JobPosting` trên trang tin và xóa thông tin liên hệ trước khi lưu |
| `src/collection/jobspy_collect.py` | Thu thập tin Indeed và LinkedIn bằng thư viện JobSpy |
| `src/collection/sitemap_it_queue.py` | Chỉ giữ tin IT trong hàng đợi lập từ sitemap |
| `src/collection/linkedin_convert.py` | Chuyển tin LinkedIn lưu từ trình duyệt sang định dạng chung |
| `src/collection/build_raw_index.py` | Lập danh mục công khai `data/raw_index.csv`, không kèm nội dung tin |
| `src/processing/merge_clean.py` | Hợp nhất mọi nguồn, làm sạch, giữ tin IT 2026, gom tin trùng, lập thống kê |
| `src/processing/quality_check.py` | Kiểm tra chất lượng dữ liệu theo ngưỡng định trước (đạt hoặc chưa đạt) |
| `src/processing/split_dataset.py` | Chia tập phát triển và bộ kiểm thử theo thời gian, khóa bộ kiểm thử, xuất tệp Label Studio |
| `src/processing/suggested_labels.py` | Đưa nhãn gợi ý vào tệp Label Studio để rà soát |

## Đầu ra

Mọi đường dẫn nằm trong thư mục dữ liệu `KLTN_DATA` (mặc định `data/job_postings_2026`). Trỏ `KLTN_DATA` sang một bản sao để chạy thử mà không đụng dữ liệu chính.

| Bước | Mã bước | Cách chạy | Đầu ra chính |
|---|---|---|---|
| 1. Thu thập | `collect` | Chạy nền | `raw/<trang>.jsonl`, `raw_csv/<trang>.csv` |
| 2. Hợp nhất và làm sạch | `clean` | Tự động | `processed/it_postings_2026.jsonl`, `.csv`, `statistics.md` |
| 3. Kiểm tra chất lượng | `quality_check` | Tự động | `processed/quality_report.md` |
| 4. Khóa bộ kiểm thử | `lock_test_set` | Một lần, kèm `--confirm` | `evaluation/dev_2026.jsonl`, `test_2026.jsonl`, `test_set_lock.txt` |

```bash
python src/pipeline.py                              # trạng thái từng bước
python src/pipeline.py run clean                    # chạy một bước
python src/pipeline.py run lock_test_set --confirm  # khóa bộ kiểm thử (một lần, sau khi bước 3 đạt)
```

## Bước 1: Thu thập

Mọi lệnh `run` chạy tiếp được. Khi bị ngắt, chạy lại đúng lệnh đó để làm tiếp từ chỗ dừng.

**1.1 Lưu `robots.txt` làm minh chứng**

```bash
python src/collection/crawl.py robots
```

**1.2 Lập hàng đợi tin cần lấy**

TopCV và CareerViet được lấy mẫu ngẫu nhiên theo dải mã tin trong năm. Các trang còn lại lấy từ danh sách tin hoặc sitemap.

```bash
python src/collection/crawl.py sample  --site topcv      --id-min 1975000    --id-max 2345000    --rate 0.08
python src/collection/crawl.py sample  --site careerviet --id-min 0x35C64000 --id-max 0x35C90800 --rate 0.10
python src/collection/crawl.py listing --site itviec
python src/collection/crawl.py listing --site topdev
python src/collection/crawl.py listing --site careerlink --rate 0.15
python src/collection/crawl.py listing --site vietnamworks
python src/collection/crawl.py listing --site glints
python src/collection/crawl.py listing --site 123job
```

Sitemap của VietnamWorks, Glints và CareerLink gồm mọi ngành nghề, nên hàng đợi được lọc theo tên tin bằng `sitemap_it_queue.py`. Hàng đợi đầy đủ được giữ trong `state/full_queues/`.

**1.3 Tải tin**

Mỗi trang là một máy chủ riêng nên có thể chạy song song ở nhiều cửa sổ:

```bash
python src/collection/crawl.py run --site topcv --delay 12
python src/collection/crawl.py run --site careerviet
python src/collection/crawl.py run --site itviec
# tương tự cho topdev, careerlink, vietnamworks, glints và 123job
```

Tùy chọn: `--only-night` chỉ chạy từ 22:00 đến 06:00, `--hours 8` dừng sau 8 giờ. `python src/collection/crawl.py status` xem tiến độ, `python src/collection/crawl.py export` xuất bản CSV.

**1.4 Indeed và LinkedIn bằng JobSpy**

```bash
python src/collection/jobspy_collect.py --site indeed
python src/collection/jobspy_collect.py --site linkedin
```

Chương trình tìm lần lượt 37 từ khóa IT (tiếng Anh và tiếng Việt) tại Việt Nam, bỏ qua tin đã có, nghỉ 5 đến 8 giây trước mỗi trang chi tiết và 10 đến 20 giây giữa các trang kết quả. Từ khóa đã xong được ghi vào `state/jobspy_<site>_done.txt`. Ngoài ra có 59 tin LinkedIn lưu từ trình duyệt, chuyển sang định dạng chung bằng `linkedin_convert.py`. Ngày đăng của nhóm tin này được ước tính từ thời gian tương đối như "5 days ago".

**1.5 Danh mục dữ liệu thô**

```bash
python src/collection/build_raw_index.py
```

Lệnh này tạo `data/raw_index.csv`, mỗi bản ghi thô một dòng gồm nguồn, mã tin, URL, ngày đăng, thời điểm thu thập và công cụ (`crawler`, `jobspy` hoặc `browser_export`). Tệp này được công bố thay cho nội dung tin.

### Nguyên tắc thu thập

- `crawl.py` (tám trang trong nước) đọc `robots.txt` và bỏ qua mọi đường dẫn bị cấm. `jobspy_collect.py` (Indeed, LinkedIn) không có bước này.
- Một luồng. Giãn cách 4 giây giữa các lần truy cập (TopCV 7 giây) cộng thêm một khoảng ngẫu nhiên. Tự chờ và thử lại khi gặp lỗi 429.
- `crawl.py` ghi rõ mục đích nghiên cứu trong User-Agent.
- Xóa email, số điện thoại và dòng liên hệ **trước khi lưu**. Không lưu tên người liên hệ.
- Ghi nhật ký từng lần truy cập vào `state/log_<trang>.csv`.
- Không vượt các lớp chống truy cập tự động. Các trang chặn chương trình (JobsGO, Vieclam24h) hoặc cấm toàn bộ trong `robots.txt` (MyWork) không được sử dụng.

## Bước 2: Hợp nhất và làm sạch

```bash
python src/pipeline.py run clean
```

- Gộp mọi nguồn, kể cả hai cách lấy tin LinkedIn.
- Bỏ thẻ HTML, ký tự HTML và ký tự vô hình. Chuẩn hóa Unicode và khoảng trắng.
- Che email và số điện thoại còn sót, không che nhầm các chuỗi số khác như mã tin hay quy mô công ty.
- Cắt phần phúc lợi. Thêm cột `seniority_std` (cấp bậc chuẩn: Intern/Fresher, Junior, Middle, Senior, Lead/Manager, Unknown) và `province` (tỉnh/thành: Ho Chi Minh City, Hanoi, Da Nang, Multiple locations, Remote, Other province, Unknown).
- Giữ tin IT, gán tháng đăng, giữ năm 2026, bỏ tin quá ngắn và gom tin trùng giữa các trang.

Ngày đăng trên TopCV có thể là ngày làm mới tin, nên tháng đăng được ước tính theo mã tin (cột `estimated_month`). Ngày gốc vẫn giữ ở cột `posted_date`. TopDev chỉ có ngày cập nhật gần nhất nên tin TopDev được xem là đang đăng tại thời điểm thu thập.

## Bước 3: Kiểm tra chất lượng

Các ngưỡng nằm ở đầu `src/processing/quality_check.py`:

- Ít nhất 3.000 tin IT năm 2026.
- TopCV cộng CareerViet: ít nhất 30 tin mỗi tháng từ tháng 1 đến tháng 6. TopCV: ít nhất 30 tin mỗi tháng từ tháng 7 đến tháng 10 (để so sánh cùng kỳ).
- Đủ tin tháng 9 đến tháng 12, từ ít nhất 3 nguồn, cho bộ kiểm thử. Tập phát triển có ít nhất 400 tin.
- Không còn thông tin liên hệ, thẻ HTML hay mã tin trùng.

Bộ kiểm thử chỉ được khóa khi mọi điều kiện dành cho nó đều đạt.

## Bước 4: Chia dữ liệu và khóa bộ kiểm thử

```bash
python src/pipeline.py run lock_test_set --confirm
```

- **Tập phát triển:** mọi tin IT tháng 1 đến tháng 8/2026, trừ các tin thuộc bộ kiểm thử. Từ điển và quy tắc chỉ được điều chỉnh trên tập này.
- **Bộ kiểm thử:** 100 tin tháng 9 đến tháng 12/2026, chọn ngẫu nhiên (seed 2026), chia đều theo nguồn và theo tháng.
- Sau khi chọn, danh sách mã tin được khóa bằng SHA-256 trong `evaluation/test_set_lock.txt` và chương trình từ chối chọn lại.
