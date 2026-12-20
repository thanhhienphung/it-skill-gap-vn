# Mô hình trích xuất kỹ năng (bước 5a và 5b)

[English](models.md) | **Tiếng Việt**

Bước 5 chạy hai mô hình trên cùng các tin tuyển dụng. Mỗi mô hình là một bước riêng, có notebook riêng, nên có thể chạy vào ngày khác nhau hoặc trên máy khác nhau. Bước 1 đến 4 nằm trong [`data_collection.vi.md`](data_collection.vi.md), bước 6 đến 12 nằm trong [`analysis.vi.md`](analysis.vi.md).

| | Bước 5a: Qwen3-8B | Bước 5b: PhoBERT |
|---|---|---|
| Cấu hình | EXP02 | EXP03 |
| Phương pháp | Mô hình ngôn ngữ lớn, zero-shot. Mô hình đọc tin và trả về danh sách kỹ năng, không cần huấn luyện | Mô hình ngôn ngữ tiếng Việt. Mô hình được huấn luyện trên nhãn của bộ ICAIN, rồi gán nhãn kỹ năng cho từng từ |
| Đầu vào | Tập phát triển, bộ kiểm thử | Nhãn ICAIN (để huấn luyện), bộ kiểm thử |
| Phần cứng | GPU NVIDIA khoảng 8 GB trở lên (Colab T4) | Nên dùng GPU. Chạy được bằng CPU nhưng chậm hơn |
| Notebook | [`step5a_qwen3_colab.ipynb`](../notebooks/step5a_qwen3_colab.ipynb) | [`step5b_phobert_colab.ipynb`](../notebooks/step5b_phobert_colab.ipynb) |
| Trọng số | `models/pretrained/Qwen3-8B` | `models/pretrained/phobert-base-v2` |
| Mã nguồn | `src/models/run_models.py` | `src/models/run_models.py` |

Cả hai bước cần bước 4 (bộ kiểm thử đã khóa). Hai bước không phụ thuộc nhau.

## Chuẩn bị

1. **Cùng cấu trúc thư mục ở mọi nơi.** Các lệnh dùng đường dẫn tính từ thư mục gốc của kho. Trên Google Colab, kho được chép vào `MyDrive/KLTN/it-skill-gap-vn/` với cùng cấu trúc.
2. **Trọng số mô hình** đặt trong `models/pretrained/`. Có thể đặt ở nơi khác bằng `KLTN_QWEN_DIR` và `KLTN_PHOBERT_DIR`.
3. **Thư viện:** cài [PyTorch](https://pytorch.org/get-started/locally/), sau đó `pip install -r requirements-gpu.txt`. Colab đã có sẵn PyTorch.
4. **Kiểm tra trước khi chạy.** Lệnh `check` đọc đầu vào, trọng số, tokenizer và phần cứng mà không chạy mô hình. Dòng cuối là `Result: READY` (sẵn sàng) hoặc `Result: NOT READY` (chưa sẵn sàng), kèm danh sách phần còn thiếu.

## Bước 5a: Qwen3-8B

```bash
python src/models/run_models.py check --model qwen
python src/models/run_models.py qwen --split test         # bộ kiểm thử đã khóa (100 tin)
python src/models/run_models.py qwen --split dev          # tập phát triển (1.486 tin)
```

Dự đoán trên bộ kiểm thử được chấm điểm ở bước 8. Dự đoán trên tập phát triển cho ra danh sách tên kỹ năng mới cần duyệt ở bước 7.

| Thiết lập | Giá trị |
|---|---|
| Revision của mô hình | `b968826d9c46dd6066d109eabc6255188de91218` |
| Độ chính xác | Nén 4-bit NF4 (bitsandbytes) |
| Cách sinh | `temperature = 0`, tắt chế độ suy luận, tối đa 1.024 token đầu ra |
| Câu lệnh gợi ý (prompt) | Giữ nguyên như bài báo ICAIN để kết quả so sánh được |

Đầu ra trong `data/job_postings_2026/skills/predictions/<split>/`:

| Tệp | Nội dung |
|---|---|
| `qwen.jsonl` | Kỹ năng tìm thấy trong từng tin, kèm vị trí trong văn bản |
| `qwen_raw.jsonl` | Câu trả lời gốc của mô hình cho từng tin |
| `qwen_meta.json` | Mô hình, revision, thiết lập, ngày chạy và số tin |

## Bước 5b: PhoBERT

```bash
python src/models/run_models.py check --model phobert
python src/models/run_models.py phobert            # huấn luyện 5 seed, dự đoán 256 token đầu của mỗi tin
python src/models/run_models.py phobert-sliding    # dự đoán cả tin bằng cửa sổ trượt (kết quả chính)
```

| Thiết lập | Giá trị |
|---|---|
| Mô hình gốc | `vinai/phobert-base-v2` |
| Dữ liệu huấn luyện | Đáp án của bộ ICAIN (`data/icain/gold/train_gold.jsonl`, `val_gold.jsonl`) |
| Huấn luyện | 8 epoch, learning rate 3e-5, batch 16, độ dài tối đa 256 token |
| Seed | 42, 13, 123, 7, 2024 |
| Cửa sổ trượt | Mỗi đoạn tối đa 256 token, cắt theo ranh giới từ, gối 32 từ |

PhoBERT chỉ đọc tối đa 256 token mỗi lần. Tin năm 2026 dài hơn nhiều so với tin của bộ ICAIN, nên nếu chỉ đọc 256 token đầu thì mô hình bỏ sót phần lớn kỹ năng. Lệnh `phobert-sliding` dùng lại 5 mô hình đã huấn luyện và đọc từng tin theo từng đoạn. Kết quả seed 42 của lệnh này là kết quả chính của EXP03. Kết quả cắt 256 token được giữ lại để đối chiếu với bài báo.

Đầu ra:

| Tệp | Nội dung |
|---|---|
| `skills/models/phobert_s<seed>/` | Mô hình đã huấn luyện của từng seed |
| `skills/predictions/test/phobert.jsonl` | Kết quả chính của EXP03: cửa sổ trượt, seed 42 |
| `skills/predictions/test/phobert_sliding_s<seed>.jsonl` | Cửa sổ trượt, từng seed |
| `skills/predictions/test/phobert_truncated256.jsonl`, `phobert_truncated256_s<seed>.jsonl` | Chỉ đọc 256 token đầu, như bài báo ICAIN |
| `skills/models/phobert_icain_check.json`, `phobert_sliding_icain_check.json` | Điểm của từng seed trên 286 tin kiểm thử của bộ ICAIN |

Bước kiểm tra trên bộ ICAIN xác nhận việc huấn luyện giống bài báo: micro-F1 trung bình của 5 seed trên bộ kiểm thử ICAIN cần gần 0,610.

## Chạy trên Google Colab

1. Chép kho lên Google Drive với cùng cấu trúc thư mục, chép trọng số vào `models/pretrained/`.
2. Mở notebook của bước cần chạy trong Colab.
3. Chọn **Runtime > Change runtime type > T4 GPU**.
4. Chạy các ô từ trên xuống. Các ô đầu gắn Google Drive, cài thư viện và chạy `check`.
5. Chép `data/job_postings_2026/skills/predictions/` về kho ở máy. Với bước 5b, chép thêm hai tệp `*_icain_check.json` trong `skills/models/`. Các mô hình đã huấn luyện để lại trên Drive.

## Chạy tiếp khi bị ngắt

Mọi lệnh có thể dừng và chạy lại. Tin đã có dự đoán và seed đã huấn luyện được bỏ qua. Trên Colab, nếu phiên bị ngắt, kết nối lại rồi chạy notebook từ đầu.

## Bước tiếp theo

Sau bước 5, chạy `python src/pipeline.py` để xem bước tiếp theo. Cách lập đáp án, chấm điểm và so sánh các cấu hình nằm trong [`analysis.vi.md`](analysis.vi.md).
