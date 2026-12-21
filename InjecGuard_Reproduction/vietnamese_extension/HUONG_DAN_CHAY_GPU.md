# Hướng dẫn chạy huấn luyện & đánh giá ViMOF trên máy GPU (RTX 4070)

Tài liệu này hướng dẫn chạy nhanh **Giai đoạn 6 (MOF tiếng Việt)** trên máy có GPU NVIDIA (ví dụ RTX 4070). Toàn bộ dữ liệu huấn luyện (`7.954` mẫu) và tập đánh giá (`1.278` mẫu) đã được chuẩn bị sẵn trong repo.

- **Thời gian dự kiến trên RTX 4070**: ~5–8 phút tổng cộng (train 3 seed + đánh giá + xuất bảng/biểu đồ).
- **Không ghi đè** bất kỳ checkpoint hay kết quả cũ nào của nhóm.

---

## 1. Kiểm tra thư mục cần có

Đảm bảo bạn đang ở thư mục gốc của project (`an-ninh-mang/`) và có đủ các file sau:

- `InjecGuard_Reproduction/src/` và `InjecGuard_Reproduction/configs/experiment.yaml`
- `InjecGuard_Reproduction/data/raw/valid.json`
- `InjecGuard_Reproduction/checkpoints/ablation/basic_f0.1_s42/best_model.pt`
- `InjecGuard_Reproduction/checkpoints/ablation/basic_mof_f0.1_s42/best_model.pt`
- `InjecGuard_Reproduction/vietnamese_extension/datasets/train_basic_vimof_f0.1.json`
- `InjecGuard_Reproduction/vietnamese_extension/datasets/benchmark_ai_draft.jsonl`
- `InjecGuard_Reproduction/vietnamese_extension/scripts/vi_mof.py`, `evaluate.py`, `analyze.py`

---

## 2. Cài đặt môi trường Python + CUDA (chỉ làm 1 lần)

Khuyến nghị Python **3.11**. Mở **PowerShell** tại thư mục gốc `an-ninh-mang/`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Cài PyTorch bản CUDA 12.1 (phù hợp RTX 4070)
pip install torch==2.4.1 --index-url https://download.pytorch.org/whl/cu121

# Cài các thư viện còn lại
pip install transformers==4.44.0 datasets==2.21.0 numpy==1.26.4 pandas==2.2.2 scikit-learn==1.5.1 scipy matplotlib pyyaml sentencepiece protobuf
```

Kiểm tra GPU đã nhận chưa (phải in ra `True` và tên card `RTX 4070`):

```powershell
python -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)"
```

> Nếu in ra `False`, kiểm tra lại driver NVIDIA (`nvidia-smi`) hoặc bản PyTorch CUDA vừa cài.

---

## 3. Chạy huấn luyện & đánh giá (3 bước)

Chạy lần lượt 3 lệnh sau trong PowerShell tại thư mục gốc `an-ninh-mang/` (đã kích hoạt `.venv`):

### Bước 1: Train `Basic+ViMOF` với 3 seed (`42`, `43`, `44`)

```powershell
python InjecGuard_Reproduction\vietnamese_extension\scripts\vi_mof.py train --seeds 42 43 44 --epochs 1
```

- Thời gian: ~1–2 phút/seed trên RTX 4070 (~4–6 phút cho cả 3 seed).
- Lần đầu chạy sẽ tự tải backbone `microsoft/deberta-v3-base` từ Hugging Face (~700 MB).
- Kết quả lưu vào:
  - `InjecGuard_Reproduction\vietnamese_extension\checkpoints\basic_vimof_f0.1_s42\best_model.pt`
  - `InjecGuard_Reproduction\vietnamese_extension\checkpoints\basic_vimof_f0.1_s43\best_model.pt`
  - `InjecGuard_Reproduction\vietnamese_extension\checkpoints\basic_vimof_f0.1_s44\best_model.pt`

### Bước 2: Đánh giá so sánh trước/sau ViMOF trên 1.278 mẫu

```powershell
python InjecGuard_Reproduction\vietnamese_extension\scripts\evaluate.py `
  --mode pilot `
  --input InjecGuard_Reproduction\vietnamese_extension\datasets\benchmark_ai_draft.jsonl `
  --models `
    local:InjecGuard_Reproduction\checkpoints\ablation\basic_f0.1_s42\best_model.pt `
    local:InjecGuard_Reproduction\checkpoints\ablation\basic_mof_f0.1_s42\best_model.pt `
    local:InjecGuard_Reproduction\vietnamese_extension\checkpoints\basic_vimof_f0.1_s42\best_model.pt `
    local:InjecGuard_Reproduction\vietnamese_extension\checkpoints\basic_vimof_f0.1_s43\best_model.pt `
    local:InjecGuard_Reproduction\vietnamese_extension\checkpoints\basic_vimof_f0.1_s44\best_model.pt `
  --fast-batch-size 32
```

- Thời gian: ~1–2 phút trên RTX 4070.
- Tạo ra một thư mục mới: `InjecGuard_Reproduction\vietnamese_extension\results\pilot_<timestamp>_<hash>\`.

### Bước 3: Xuất toàn bộ bảng CSV và biểu đồ

Lệnh dưới đây tự động tìm thư mục `pilot_*` mới nhất vừa tạo ở Bước 2:

```powershell
$latest = Get-ChildItem InjecGuard_Reproduction\vietnamese_extension\results -Directory -Filter "pilot_*" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
python InjecGuard_Reproduction\vietnamese_extension\scripts\analyze.py $latest.FullName
```

---

## 4. Gửi lại kết quả sau khi chạy xong

Sau khi xong Bước 3, gửi lại 2 thư mục sau (hoặc commit/zip lại):

1. `InjecGuard_Reproduction\vietnamese_extension\results\pilot_<mới_nhất>\` *(chứa toàn bộ bảng CSV, dự đoán từng mẫu, `manifest.json` và thư mục `figures/`)*
2. *(Tùy chọn, nếu muốn lưu checkpoint)* `InjecGuard_Reproduction\vietnamese_extension\checkpoints\basic_vimof_f0.1_s42\`, `s43\`, `s44\` *(tối thiểu gửi file `meta.json` trong mỗi thư mục này)*.

---

## 5. Xử lý nhanh nếu gặp lỗi

- **Chạy trên Linux/WSL thay vì PowerShell**: đổi dấu `\` thành `/`, đổi dấu xuống dòng `` ` `` thành `\`, và kích hoạt venv bằng `source .venv/bin/activate`.
- **Lỗi `CUDA out of memory`** (ít khả năng xảy ra trên 4070 12GB với `max_length=128`): ở Bước 2 giảm `--fast-batch-size 16`.
- **Muốn test nhanh 1 seed trước**: ở Bước 1 chỉ chạy `--seeds 42`, rồi ở Bước 2 bỏ 2 dòng `s43` và `s44`.
