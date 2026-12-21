# Chạy bước 5a trên Kaggle

[English](run_on_kaggle.md) | **Tiếng Việt**

[Kaggle Notebooks](https://www.kaggle.com/code) cho dùng khoảng 30 giờ GPU mỗi tuần, mỗi phiên tối đa 12 giờ. Đây là lựa chọn tốt để chạy Qwen3-8B (bước 5a) khi Google Colab không cấp GPU. Kết quả giống hệt khi chạy trên Colab: cùng mô hình, cùng revision và cùng thiết lập.

Hướng dẫn này chỉ dành cho bước 5a. Bước 5b (PhoBERT) chạy trên [Google Colab](run_on_colab.vi.md) hoặc trên máy có PyTorch.

## Cần chuẩn bị

| Mục | Chi tiết |
|---|---|
| Tài khoản Kaggle | Đã xác minh số điện thoại trong **Settings**. Nếu chưa, Kaggle không cấp GPU và Internet |
| Kaggle CLI | `pip install kaggle`, rồi đăng nhập bằng `kaggle auth login` hoặc API token trong `~/.kaggle/kaggle.json` |
| Đã xong bước 1 đến 4 | Bộ kiểm thử đã khóa: có tệp `data/job_postings_2026/evaluation/test_set_lock.txt` |

Không cần tải trọng số mô hình lên. Notebook tự tải Qwen3-8B từ Hugging Face theo revision cố định.

## Cách hoạt động

```mermaid
flowchart LR
    A[Máy của bạn] -->|1 đóng gói| B[Dataset Kaggle riêng tư]
    B --> C[Notebook Kaggle<br/>GPU T4]
    C -->|2 dự đoán| D[Output của notebook]
    D -->|3 tải về và gộp| A
```

Các script nằm trong [`notebooks/kaggle/`](../notebooks/kaggle/):

| Tệp | Việc tệp đó làm | Chạy ở đâu |
|---|---|---|
| `build_bundle.py` | Đóng gói mã, cấu hình và các tập dữ liệu thành `bundle.zip` | Máy của bạn |
| `run_step5a.py` | Chạy Qwen3-8B và lưu dự đoán làm output của notebook | Kaggle |
| `kernel-metadata.json` | Thiết lập notebook: GPU, Internet, riêng tư, dataset | Kaggle CLI |
| `merge_predictions.py` | Gộp dự đoán tải về vào thư mục trên máy | Máy của bạn |

Chạy mọi lệnh từ thư mục gốc của repository. Thay `<username>` bằng tên tài khoản Kaggle của bạn.

## Bước 1: đóng gói và tải lên

```bash
python notebooks/kaggle/build_bundle.py kaggle_bundle <username>
```

Lệnh này tạo `kaggle_bundle/bundle.zip` và `kaggle_bundle/dataset-metadata.json`. Gói không có trọng số mô hình, không có nhãn vàng và không có dữ liệu thô. Gói có kèm các dự đoán Qwen đã có, nên lượt chạy mới sẽ bỏ qua các tin đã xong.

Tải lên dưới dạng dataset **riêng tư**:

```bash
kaggle datasets create -p kaggle_bundle -r zip                       # lần đầu
kaggle datasets version -p kaggle_bundle -r zip -m "Update bundle"  # các lần sau
```

Gói có nội dung tin tuyển dụng, vì vậy luôn để dataset ở chế độ riêng tư.

## Bước 2: chạy notebook

1. Chép `notebooks/kaggle/run_step5a.py` và `notebooks/kaggle/kernel-metadata.json` vào một thư mục mới, ví dụ `kaggle_kernel/`.
2. Trong `kernel-metadata.json`, thay `<username>` ở cả hai chỗ.
3. Trong `run_step5a.py`, đặt `SPLIT` là `"test"` (100 tin) hoặc `"dev"` (1.486 tin).
4. Đẩy lên và chạy notebook:

```bash
kaggle kernels push -p kaggle_kernel --accelerator NvidiaTeslaT4
kaggle kernels status <username>/kltn-step5a-qwen
```

Trạng thái chuyển từ `QUEUED` sang `RUNNING` rồi `COMPLETE`. Bạn cũng có thể xem log trên trang notebook ở kaggle.com.

**Lưu ý quan trọng:** Kaggle chỉ lưu output khi script tự kết thúc. Đừng hủy phiên đang chạy, nếu không các tin đã xong trong phiên đó sẽ mất. Script tự dừng sau `MAX_HOURS` (11,5 giờ), trước giới hạn 12 giờ.

## Bước 3: tải kết quả về và gộp

```bash
kaggle kernels output <username>/kltn-step5a-qwen -p kaggle_output
python notebooks/kaggle/merge_predictions.py kaggle_output/predictions/dev data/job_postings_2026/skills/predictions/dev
python src/models/run_models.py check --model qwen
```

Nếu đã chạy bộ kiểm thử thì thay `dev` bằng `test` trong đường dẫn. Lệnh gộp giữ nguyên các dự đoán đã có, chỉ thêm tin mới và sao lưu bản cũ (`*.bak_<thời gian>`) trước. Bước kiểm tra cho biết bao nhiêu tin đã có dự đoán.

## Bước 4: lặp lại đến khi xong mọi tin

Tập phát triển cần khoảng 17 đến 25 giờ GPU, nên mất hai đến ba phiên. Trước mỗi phiên mới, chạy lại bước 1 với `kaggle datasets version` để gói có các dự đoán mới nhất. Sau đó chạy lại bước 2 và 3.

Khi bước kiểm tra báo đủ tin, chạy `python src/pipeline.py` và tiếp tục với bước 6 trong [analysis.vi.md](analysis.vi.md).

## Mẹo

- Với cùng một tập dữ liệu, mỗi lúc chỉ chạy ở một nơi. Hai lượt chạy cùng ghi vào `qwen.jsonl` có thể ghi đè lên nhau.
- Notebook chỉ dùng một GPU dù Kaggle cấp hai. Chia mô hình 4-bit lên hai GPU T4 lại chậm hơn.
- Chạy xong thì xóa `kaggle_bundle/`, `kaggle_kernel/` và `kaggle_output/`. Bạn cũng có thể xóa dataset riêng tư trên kaggle.com.
