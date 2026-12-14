# Chạy phần còn lại của Experiment 3-4 (tự bỏ qua cấu hình đã huấn luyện xong).
# Cách dùng:  powershell -ExecutionPolicy Bypass -File .\run_remaining.ps1
# Lưu ý PowerShell 5.1: KHÔNG dùng 2>&1 / ErrorActionPreference=Stop với python.exe, vì mọi dòng
# warning trên stderr sẽ bị biến thành lỗi. Log đầy đủ đã được Python tự ghi vào thư mục logs\.
$env:PYTHONWARNINGS = "ignore"
$env:TRANSFORMERS_NO_ADVISORY_WARNINGS = "1"
Set-Location "$PSScriptRoot\src"
$py = "..\..\.venv\Scripts\python.exe"
$m = "..\checkpoints\ablation"

& $py ablation.py --seeds 42
if ($LASTEXITCODE -ne 0) { Write-Host "ablation.py loi (exit $LASTEXITCODE) - xem logs\ablation.log"; exit 1 }

& $py mof.py --models InjecGuard "local:$m\basic_f0.1_s42\last_model.pt" "local:$m\basic_aug_f0.1_s42\last_model.pt" `
    "local:$m\basic_mof_f0.1_s42\last_model.pt" "local:$m\basic_aug_mof_f0.1_s42\last_model.pt"
if ($LASTEXITCODE -ne 0) { Write-Host "mof.py loi (exit $LASTEXITCODE) - xem logs\mof.log"; exit 1 }

& $py visualization.py
Write-Host "DONE - bao lai cho Claude de hoan thien bao cao."
