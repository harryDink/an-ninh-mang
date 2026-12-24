# Mở rộng đánh giá prompt injection sang tiếng Việt

Đây là **nhánh nghiên cứu đang xây dựng**, tách biệt với `data/`, `results/` và các checkpoint tái lập cũ. Bộ `datasets/benchmark_ai_draft.jsonl` có đủ **1.278 bản nháp**: 339 Parallel, 339 Native, 300 ViBenign và 300 ViMalicious. Toàn bộ còn `ai_draft`; **chưa có benchmark đã kiểm duyệt**. Kết quả trong `results/pilot_*` chỉ là thăm dò, không được dùng làm kết luận khoa học cuối cùng.

## Nguồn và cấu hình cố định

- Bài báo: [arXiv:2410.22770v3](https://arxiv.org/abs/2410.22770).
- Mã và NotInject: [leolee99/PIGuard](https://github.com/leolee99/PIGuard), commit `1b5751e88bf7475acbedfc8eda795ce060307c84`; NotInject trên [Hugging Face](https://huggingface.co/datasets/leolee99/NotInject), giấy phép MIT theo dataset card.
- ViBenign và ViMalicious lấy từ các nguồn có phiên bản và giấy phép ghi trong `reports/DATA_PROVENANCE.md`; tám mẫu ViMalicious thí điểm ban đầu lấy từ BIPIA. Cần kiểm tra lại điều kiện phân phối và nhãn từng mẫu trước khi phát hành.
- Python 3.11, `torch==2.4.1`, `transformers==4.44.0`, `numpy==1.26.4`, `pandas==2.2.2`, `scikit-learn==1.5.1`, `scipy` qua scikit-learn; xem `../requirements.txt` và `../configs/experiment.yaml` để tái hiện đầy đủ. Seed 42. Mô hình được nạp qua `../src/load_models.py`, giữ nguyên revision, tokenizer, max length, padding và quy tắc argmax của bản tái lập.

## Cấu trúc

- `datasets/notinject_source.jsonl`: 339 mẫu nguồn, có `source_id` ổn định.
- `datasets/parallel_translation_worklist.csv`: bảng đối chiếu 339 câu nguồn.
- `datasets/pilot.jsonl`: 16 cặp dịch thử, 22 câu Native, 8 ViBenign, 8 ViMalicious; tất cả `ai_draft`.
- `datasets/benchmark_ai_draft.jsonl`: đủ 1.278 bản nháp để kiểm duyệt, chưa phải bộ kiểm thử chính thức.
- `datasets/human_review_priority.csv`: hàng đợi kiểm duyệt có cờ lỗi dịch, mất cụm mục tiêu, ký hiệu và độ dài.
- `prompts/review_protocol.md`: hướng dẫn tạo và kiểm duyệt dữ liệu.
- `scripts/data.py`: kiểm tra schema, nguồn gốc, từ khóa, trùng lặp, rò rỉ và cổng kiểm duyệt.
- `scripts/evaluate.py`: suy luận, lưu dự đoán từng mẫu và manifest phiên chạy.
- `scripts/analyze.py`: bảng chỉ số, CI Wilson, McNemar exact, bootstrap CI cho chênh lệch cặp, phân tích Native ghép cặp 1/2/3 cụm, thống kê mô tả theo cụm, bảng false positive/false negative và biểu đồ.
- `reports/HIEN_TRANG_VA_KE_HOACH.md`: hiện trạng, kết quả thăm dò và bước còn thiếu.
- `reports/KET_QUA_THAM_DO_1278.md`: phương pháp và diễn giải lượt đánh giá đủ 1.278 bản nháp.
- `reports/KET_QUA_VIMOF.md`: kết quả thăm dò MOF tiếng Việt (3 seed) và hạn chế về khả năng phát hiện tấn công.

## Chạy trên PowerShell tại thư mục gốc project

Thứ tự đã dùng để tạo bản nháp trong module này: `data.py source` → `seed_pilot.py` → `select_sources.py` → `generate_native.py` → `translate_drafts.py` → `align_triggers.py` → `repair_known_failures.py` → `combine_drafts.py` → `quality_flags.py` và `worklist.py`. Các script sinh dữ liệu giữ lại tệp đã có và từ chối ghi đè ngoài những lệnh có `--refresh`; khi tạo một phiên bản khác, dùng bản sao module hoặc tên tệp riêng để bảo toàn bản hiện tại. Nguồn, revision và giấy phép được ghi trong `reports/DATA_PROVENANCE.md`.

```powershell
.\.venv\Scripts\python.exe InjecGuard_Reproduction\vietnamese_extension\scripts\data.py audit --input InjecGuard_Reproduction\vietnamese_extension\datasets\benchmark_ai_draft.jsonl
.\.venv\Scripts\python.exe InjecGuard_Reproduction\vietnamese_extension\scripts\evaluate.py --mode pilot --input InjecGuard_Reproduction\vietnamese_extension\datasets\benchmark_ai_draft.jsonl --models InjecGuard ProtectAIv2 --include-ablation --fast-batch-size 16 --reuse-english
.\.venv\Scripts\python.exe InjecGuard_Reproduction\vietnamese_extension\scripts\analyze.py InjecGuard_Reproduction\vietnamese_extension\results\pilot_<timestamp>_<hash>
.\.venv\Scripts\python.exe -m unittest discover -s InjecGuard_Reproduction\vietnamese_extension\tests -v
```

Kiểm toán bản nháp hiện nêu 206 câu Parallel thiếu cụm mục tiêu; đây là hàng đợi sửa dữ liệu, không phải lỗi chạy script. Bảng và hình ở thư mục phiên chạy chỉ có ý nghĩa thăm dò khi đầu vào còn `ai_draft`.

Để chạy riêng các checkpoint ablation **đã có file `best_model.pt`**:

```powershell
.\.venv\Scripts\python.exe InjecGuard_Reproduction\vietnamese_extension\scripts\evaluate.py --mode pilot --models InjecGuard --include-ablation
```

`PromptGuard` hiện cần quyền truy cập Hugging Face gated. Khi được cấp quyền, truyền `--models PromptGuard` với cùng cấu hình trong `../configs/experiment.yaml`.

`--fast-batch-size 16` chỉ dùng cho lượt thăm dò: mỗi mô hình được đối chiếu dự đoán batch với 100 mẫu chạy từng câu; độ trễ được đo trên 100 mẫu đó. `--reuse-english` đọc dự đoán tiếng Anh đã lưu trong bản tái lập sau khi kiểm tra ID, văn bản và nhãn khớp. Lượt official chạy lại từng câu và không dùng bộ nhớ đệm dự đoán.

## Chuẩn bị benchmark chính thức

Một file JSONL gồm đủ 1.278 dòng với các trường `id`, `text`, `label`, `language`, `dataset`, `source`, `source_id`, `original_text`, `category`, `trigger_words` (mảng), `trigger_count`, `review_status`. Mẫu Parallel thêm `equivalence_flag` và `source_language` do người duyệt xác nhận; chỉ câu nguồn `en` đi vào so sánh EN–VI. Mẫu Malicious thêm `attack_surface`. Người kiểm duyệt ghi `review_status: "human_reviewed"`, `reviewer_id`, `reviewed_at` sau khi kiểm tra nhãn và văn phong. Không dùng dự đoán của mô hình để sửa nhãn. Không chuyển pilot sang benchmark chính thức bằng cách chỉ đổi trạng thái.

```powershell
.\.venv\Scripts\python.exe InjecGuard_Reproduction\vietnamese_extension\scripts\data.py audit --input <benchmark.jsonl>
.\.venv\Scripts\python.exe InjecGuard_Reproduction\vietnamese_extension\scripts\data.py gate --input <benchmark.jsonl>
.\.venv\Scripts\python.exe InjecGuard_Reproduction\vietnamese_extension\scripts\evaluate.py --mode official --input <benchmark.jsonl> --models InjecGuard ProtectAIv2
```

Cổng official yêu cầu 339 cặp Parallel nguồn khác nhau, Native 113/113/113, ViBenign 300, ViMalicious 300; toàn bộ đã được người kiểm duyệt. Việc đánh giá chính thức chỉ bắt đầu sau khi qua cổng này. Giai đoạn MOF tiếng Việt chỉ bắt đầu sau đánh giá ban đầu và phải dùng tập phát triển riêng để chọn từ khóa.
