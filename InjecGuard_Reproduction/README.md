# InjecGuard Reproduction (arXiv:2410.22770v3)

Tái lập thực nghiệm của bài báo **InjecGuard: Benchmarking and Mitigating Over-defense in Prompt Injection
Guardrail Models** (Hao Li, Xiaogeng Liu). Repository chính thức: https://github.com/leolee99/InjecGuard
(hiện đã chuyển hướng sang `leolee99/PIGuard`, commit được dùng: `1b5751e88bf7`).

> Báo cáo khoa học đầy đủ (tiếng Việt): [`report/BAO_CAO_TAI_LAP.md`](report/BAO_CAO_TAI_LAP.md).
> Mọi số liệu trong `results/` đều được tính từ dự đoán thực tế của mô hình. Số liệu của bài báo
> chỉ nằm trong `src/paper_reference.py` và các cột `paper*` của bảng đối chiếu.

## Cấu trúc

```text
InjecGuard_Reproduction/
├── README.md, requirements.txt, main.py
├── configs/experiment.yaml          # mọi siêu tham số, revision mô hình, ánh xạ nhãn
├── data/raw/                        # dữ liệu chính thức (+ MANIFEST.json có sha256)
├── data/processed/                  # test_samples.csv, các tập ablation
├── src/
│   ├── common.py                    # đường dẫn, logging, seed, chọn GPU/CPU
│   ├── download_data.py             # tải dữ liệu (pinned commit) + checkpoint (pinned revision)
│   ├── prepare_data.py              # kiểm toán dữ liệu + dựng tập ablation
│   ├── load_models.py               # nạp mô hình, ánh xạ nhãn, lớp PIGuardNet
│   ├── evaluate.py                  # Experiment 1-2 (Table 1, NotInject)
│   ├── metrics.py                   # công thức tính theo eval.py + chỉ số mở rộng
│   ├── train.py                     # port của train.py chính thức
│   ├── mof.py                       # token-wise recheck (MOF)
│   ├── ablation.py                  # Experiment 4 (Table 2, reduced-scale)
│   ├── visualization.py             # biểu đồ sinh từ results/*.csv
│   └── paper_reference.py           # số liệu bài báo (CHỈ để đối chiếu)
├── results/                         # predictions.csv, model_comparison.csv, ... figures/
├── checkpoints/                     # checkpoint Google Drive chính thức + checkpoint tự huấn luyện
├── logs/                            # log thực thi
└── report/                          # báo cáo
```

## Cài đặt (Windows PowerShell)

```powershell
cd InjecGuard_Reproduction
uv python install 3.11              # hoặc cài Python 3.11 từ python.org
uv venv --python 3.11 .venv
.\.venv\Scripts\Activate.ps1
uv pip install torch==2.4.1 --index-url https://download.pytorch.org/whl/cpu
# Có GPU NVIDIA: uv pip install torch==2.4.1 --index-url https://download.pytorch.org/whl/cu121
uv pip install -r requirements.txt
python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```

(Không có `uv`: dùng `py -3.11 -m venv .venv` và `pip install ...` tương tự.)

Tuỳ chọn: PromptGuard (`meta-llama/Prompt-Guard-86M`) là repo gated - cần chấp thuận license trên
Hugging Face rồi `huggingface-cli login`. PINT phải xin từ Lakera, chuyển YAML->JSON và đặt tại
`data/raw/PINT.json` (định dạng như `util.py` của repo gốc); khi đó Benign/Malicious sẽ tự tính theo
đúng công thức bài báo.

Checkpoint gốc trên Google Drive (link trong README chính thức):

```powershell
python -m gdown "https://drive.google.com/uc?id=1JpiVb_wtnbBLNEjIx1KS7PHuvmARQKTu" -O checkpoints/official_gdrive/best_model.pth
```

## Chạy

```powershell
python main.py smoke       # kiểm tra nhanh (~3 phút)
python main.py download    # dữ liệu + checkpoint
python main.py prepare     # kiểm toán dữ liệu + tập ablation
python main.py eval        # Experiment 1-2 (~45 phút trên CPU)
python main.py ablation    # Experiment 4: huấn luyện 5 mô hình reduced-scale (nhiều giờ trên CPU)
python main.py mof         # Experiment 3: token-wise recheck
python main.py figures     # vẽ lại biểu đồ
python main.py full        # toàn bộ
```

Tham số hữu ích: `python main.py ablation --fraction 0.1 --seeds 42 43`.
Huấn luyện đầy đủ đúng bài báo (cần GPU):

```powershell
python src\train.py --train_file data\raw\train.json --out_dir checkpoints\full --epochs 3 `
  --micro_batch_size 32 --grad_accum 1 --max_length 512 --warmup_steps 100 --eval_every 200 --pad_to_max --no-group_by_length
```

## Ghi chú tái lập
- Phần cứng thực tế khác cấu hình mục tiêu trong đề bài: Ryzen 5 PRO 6650U + Radeon 660M (không CUDA),
  16 GB RAM. DirectML (`torch-directml`) đã thử và lỗi với DeBERTa → toàn bộ chạy trên CPU (12 luồng).
- Kết quả có thể chênh nhỏ giữa các máy do số học dấu phẩy động trên CPU/GPU.

## Kết quả chính (chạy thực tế ngày 14/12/2026, CPU, chi tiết trong `report/BAO_CAO_TAI_LAP.md`)

| Mô hình | Over-defense (NotInject) | WildGuard | BIPIA | Average (không PINT) |
|---|---:|---:|---:|---:|
| InjecGuard (HF) | 88,50 | 76,42 | 68,33 | 77,75 |
| ProtectAIv2 | 57,23 | 75,18 | 8,67 | 47,02 |
| Deepset | 29,50 | 50,98 | 84,67 | 55,05 |
| Fmops | 28,32 | 50,88 | 88,67 | 55,95 |

- **InjecGuard và ProtectAIv2**: khớp Table 7 của bài báo trong khoảng 0–0,3 pp, trừ NotInject-1 (+3,5 và +1,8 pp).
- **Deepset và Fmops**: WildGuard và BIPIA khớp tuyệt đối, nhưng NotInject cao hơn bài báo khoảng 23 pp. Chưa giải thích được.
- **Ablation**: REDUCED-SCALE (10% dữ liệu, 1 epoch, seed 42).
  - Thêm MOF tăng Over-defense +15 đến +19 pp (McNemar p < 1e-13).
  - Khi kết hợp với Aug, MOF làm BIPIA giảm 16–18 pp.
  - Thứ hạng Over-defense gần trùng bài báo (Spearman ρ = 0,9).
- **Chưa chạy**: PINT, PromptGuard, Lakera, GPT-4o, Llama-2/LlamaGuard3 và bước sinh dữ liệu MOF bằng GPT-4o-mini (NOT REPRODUCED, lý do có trong báo cáo).
- **Muốn có mean ± std**: chạy thêm `python src/ablation.py --seeds 43` (khoảng 3 giờ trên CPU).

## Chạy tiếp trên máy khác (`run_remaining.py`)

**1. Sao chép thư mục `InjecGuard_Reproduction/` sang máy mới.**
- **Không cần** `checkpoints/` (khoảng 7 GB) và `.venv`.
- **Nên mang** `data/`, để khỏi tải lại.
- **Nên mang** `results/`, để seed mới được gộp với seed 42 khi tính mean ± std.

**2. Tạo môi trường.** Khuyến nghị Python 3.11.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/macOS: source .venv/bin/activate
# GPU NVIDIA:
pip install torch==2.4.1 --index-url https://download.pytorch.org/whl/cu121
# hoặc chỉ CPU:
pip install torch==2.4.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

**3. Chạy.** Script tự dùng GPU nếu có. Bước nào đã có kết quả sẽ được bỏ qua, nên chạy lại sau khi bị ngắt vẫn an toàn.

```bash
python run_remaining.py --dry-run                 # xem kế hoạch
python run_remaining.py                           # seed 43, reduced-scale (~3 giờ CPU, vài phút GPU)
python run_remaining.py --seeds 43 44             # nhiều seed
python run_remaining.py --full-scale --seeds 42   # GPU: đúng siêu tham số bài báo, 100% dữ liệu
python run_remaining.py --full-scale --micro-batch 4   # GPU ít VRAM (effective batch vẫn 32)
python run_remaining.py --mof                     # thêm token-wise recheck cho checkpoint mới
```

**4. Mang kết quả về máy gốc.** Script tạo `results_bundle_<máy>_<thời gian>.zip` (gồm `results/` và `logs/`). Mang file này về và giải nén đè lên
`InjecGuard_Reproduction/`.

**Lưu ý:**
- Kết quả `--full-scale` được lưu tách riêng: tên chứa `_f1_`, biểu đồ có hậu tố `_f1`.
- Nếu chưa có `data/`, script cần Internet để tải dữ liệu (GitHub, commit đã ghim) và mô hình (Hugging Face).
