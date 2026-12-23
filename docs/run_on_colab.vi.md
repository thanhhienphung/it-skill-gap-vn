# Chạy bước 5 trên Google Colab

[English](run_on_colab.md) | **Tiếng Việt**

Bước 5 chạy hai mô hình trích xuất kỹ năng. Qwen3-8B (bước 5a) cần GPU, và Google Colab cho dùng GPU miễn phí. Hướng dẫn này trình bày cách chạy bước 5a và 5b trên Colab từ đầu đến cuối. Các bước còn lại chạy trên máy của bạn.

## Cần chuẩn bị

| Mục | Chi tiết |
|---|---|
| Tài khoản Google | Còn trống khoảng 20 GB trên Google Drive cho trọng số mô hình (Qwen3-8B khoảng 16 GB) |
| Đã xong bước 1 đến 4 | Bộ kiểm thử đã khóa: có tệp `data/job_postings_2026/evaluation/test_set_lock.txt` |
| Trọng số mô hình | [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B) (revision `b968826d9c46dd6066d109eabc6255188de91218`) và [PhoBERT-base-v2](https://huggingface.co/vinai/phobert-base-v2) |

## Cách hoạt động

```mermaid
flowchart LR
    A[Máy của bạn<br/>bước 1 đến 4] -->|chép repository| B[Google Drive]
    B --> C[Notebook Colab<br/>GPU T4]
    C -->|dự đoán| B
    B -->|chép dự đoán về| D[Máy của bạn<br/>bước 6 đến 13]
```

Notebook đọc và ghi thẳng vào thư mục repository trên Google Drive. Không có gì lưu trong runtime của Colab, nên khi mất kết nối thì phần đã chạy xong vẫn còn.

## Bước 1: chép repository lên Google Drive

Chép thư mục repository vào `MyDrive/KLTN/it-skill-gap-vn/`, giữ nguyên cấu trúc thư mục. Colab chỉ cần các phần sau:

| Thư mục hoặc tệp | Lý do |
|---|---|
| `src/`, `configs/`, `requirements-gpu.txt` | Mã nguồn và cấu hình |
| `data/icain/gold/` | Nhãn huấn luyện cho PhoBERT (bước 5b) |
| `data/job_postings_2026/evaluation/` | Tập phát triển, bộ kiểm thử và tệp khóa bộ kiểm thử |
| `models/pretrained/Qwen3-8B/` | Trọng số Qwen3-8B (bước 5a) |
| `models/pretrained/phobert-base-v2/` | Trọng số PhoBERT (bước 5b) |

Nếu bạn để ở thư mục khác, sửa `PROJECT_DIR` trong ô đầu tiên của mỗi notebook.

## Bước 2: mở notebook và chọn GPU

1. Mở Google Drive, vào `it-skill-gap-vn/notebooks/` và mở notebook bằng Google Colaboratory:
   - [`step5a_qwen3_colab.ipynb`](../notebooks/step5a_qwen3_colab.ipynb) cho Qwen3-8B
   - [`step5b_phobert_colab.ipynb`](../notebooks/step5b_phobert_colab.ipynb) cho PhoBERT
2. Chọn **Runtime > Change runtime type > T4 GPU**, rồi bấm **Save**.

## Bước 3: chạy các ô từ trên xuống

| Ô | Việc ô đó làm | Kết quả cần thấy |
|---|---|---|
| Setup | Kết nối Google Drive và mở thư mục repository | Cửa sổ đăng nhập Google, sau đó là đường dẫn thư mục |
| Install and check | Cài thư viện, kiểm tra dữ liệu, trọng số và GPU | `Result: READY` |
| Run | Chạy mô hình | Tiến độ như `40/100` |
| Output | Liệt kê các tệp dự đoán | `qwen.jsonl` hoặc `phobert.jsonl` |

Chỉ chạy ô tiếp theo khi bước kiểm tra in `Result: READY`. Nếu in `NOT READY`, chương trình sẽ liệt kê phần còn thiếu.

**Thời gian trên GPU T4** (Qwen3-8B mất khoảng 40 đến 60 giây mỗi tin)

| Lượt chạy | Số tin | Thời gian |
|---|---:|---|
| Qwen3-8B, bộ kiểm thử | 100 | Khoảng 1 đến 1,5 giờ |
| Qwen3-8B, tập phát triển | 1.486 | Khoảng 17 đến 25 giờ, chia nhiều phiên |

## Bước 4: khi phiên bị dừng

Phiên Colab miễn phí sẽ dừng sau vài giờ hoặc khi trình duyệt để yên lâu. Các tin đã chạy xong đã được lưu trên Drive. Để chạy tiếp:

1. Kết nối lại, hoặc chọn **Runtime > Disconnect and delete runtime** rồi kết nối lại.
2. Chạy lại ô **Setup** và **Install and check**. Bước kiểm tra cho biết đã xong bao nhiêu tin.
3. Chạy lại đúng ô mô hình đó. Các tin đã có dự đoán sẽ được bỏ qua.

Nếu Colab không cấp GPU trong một thời gian, hãy đợi sang ngày hôm sau hoặc dùng [Kaggle](run_on_kaggle.vi.md) cho bước 5a.

## Bước 5: chép kết quả về máy

Chép các thư mục sau từ Drive về đúng vị trí tương ứng trong repository trên máy:

| Trên Google Drive | Nội dung |
|---|---|
| `data/job_postings_2026/skills/predictions/test/` | Dự đoán trên bộ kiểm thử của cả hai mô hình |
| `data/job_postings_2026/skills/predictions/dev/` | Dự đoán của Qwen3-8B trên tập phát triển |
| `data/job_postings_2026/skills/models/*_icain_check.json` | Điểm của PhoBERT trên bộ kiểm thử ICAIN |

Sau đó kiểm tra trên máy:

```bash
python src/models/run_models.py check --model qwen
python src/pipeline.py
```

Trạng thái pipeline phải báo bước 5a và 5b là `DONE`. Tiếp tục với bước 6 trong [analysis.vi.md](analysis.vi.md).

## Mẹo

- Với cùng một tập dữ liệu, mỗi lúc chỉ chạy một notebook. Hai lượt chạy cùng ghi vào `qwen.jsonl` có thể ghi đè lên nhau.
- Xóa output trước khi lưu notebook (**Edit > Clear all outputs**) để notebook trên Drive gọn và sạch.
- Chạy xong thì chọn **Runtime > Disconnect and delete runtime** để trả GPU.
