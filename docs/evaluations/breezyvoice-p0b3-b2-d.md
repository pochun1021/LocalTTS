# P0-B3-B2-D：Windows RTX 5080 Laptop CUDA 單句驗證

## 目前狀態：BLOCKED（待 Windows 主機實測）

本機於 2026-12-08 執行 `git pull --ff-only origin main`，結果 `Already up to date`，HEAD 為 `b9a1a64cef11529495206c0152941107afc81903`。工作樹保留未追蹤的 [B2-B 原生 MPS FAIL 證據](breezyvoice-p0b3-b2-b-mps-native.json)及相關原始量測，未覆寫。執行主機是 macOS arm64 Mac mini，無法實測 Windows RTX 5080 Laptop GPU；尚未建立 Windows venv、讀取 Windows NVIDIA Driver、測試 Blackwell CUDA kernel 或產出 B2-D WAV。不得將本文件當作 CUDA PASS。

固定輸入沿用 [B2-B](breezyvoice-p0b3-b2-b.md) 的 R4 fixture `tw_terms`、既有 TN 計畫 `docs/evaluations/breezyvoice-p0b3-b1-tn-confirm.json`、seed 1986、FP32、同一模型權重與參考聲線。驗證腳本拒絕不符的 HEAD、來源 revision、模型雜湊、fixture 及參考 WAV。原生 CUDA 若失敗即保存 JSON 並停止；不自動移動 LLM、Flow 或 HiFT 至 CPU。Frontend／ONNX 實際 Execution Provider 由主機執行結果記錄。

## Windows 主機部署與執行

1. 在 Windows 主機拉取本倉庫。模型資產不由 Git 追蹤；需另行提供與 B1 manifest 雜湊相同的 `models/breezyvoice-p0b2/checkpoint`、`G2PWModel`、`bert-base-chinese`，以及上游 `source` revision `d592c9d3e8927a0f53f68616387060dcd32a05ea`（含參考 `data/example.wav`）。腳本會逐項查核；缺少資產即停止並留下 preflight 失敗紀錄。勿把模型權重提交至 Git。
2. 先在該主機執行 `nvidia-smi`、`py -3.10 --version`，確認驅動與 Python。依 [PyTorch 官方 Windows 安裝選擇器](https://pytorch.org/get-started/locally/)選定支援該 GPU 的穩定 CUDA wheel 版本與 index URL。安裝後的 CUDA kernel smoke test、`torch.cuda.get_device_capability()`、`torch.cuda.get_arch_list()` 及完整模型推論才是本次相容性證據；不能單憑硬體名稱或 `torch.cuda.is_available()` 宣稱通過。PyTorch 2.3.1 的舊 CUDA 11.8 pin 不作為 Blackwell 相容性結論。
3. 在 PowerShell 依序執行以下命令。`<版本>` 及 `<官方 CUDA index URL>` 需替換為選定值；setup 腳本拒絕覆寫已有 venv，並保存解析後的 `pip-freeze.txt`。若安裝失敗，保留完整 pip 輸出並停止，不更換模型或靜默切 CPU。

```powershell
git pull --ff-only origin main
git rev-parse HEAD
git status --short
nvidia-smi
py -3.10 --version
& .\scripts\setup_breezyvoice_p0b3_b2_d.ps1 -TorchVersion '<版本>' -TorchIndexUrl '<官方 CUDA index URL>'
$python = '.\models\breezyvoice-p0b3-b2-d\.venv\Scripts\python.exe'
& $python -c 'import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available(), torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0), torch.cuda.get_arch_list())'
$env:HF_HOME = 'models/breezyvoice-p0b2/hf-cache'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:PYTHONUTF8 = '1'
$env:PYTHONUNBUFFERED = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:MPLCONFIGDIR = "$env:TEMP\localtts-breezy-mpl"
$env:XDG_CACHE_HOME = "$env:TEMP\localtts-breezy-cache"
Start-Transcript -Path 'docs/evaluations/breezyvoice-p0b3-b2-d-console.txt'
& $python scripts/verify_breezyvoice_p0b3_b2_d.py --output docs/evaluations/breezyvoice-p0b3-b2-d-windows.json
$probeExitCode = $LASTEXITCODE
Stop-Transcript
Write-Host "Probe exit code: $probeExitCode"
```

腳本產生同名 `.wav`（成功時）及 JSON（失敗時仍保留）。請將 JSON、WAV（若存在）、console transcript、`models/breezyvoice-p0b3-b2-d/pip-freeze.txt`、`nvidia-smi` 輸出送回人工審查。敏感的主機路徑或帳號資訊可在分享前遮蔽，不可改動量測值與 traceback。

## 審查條件

驗證 JSON 必須有 NVIDIA Driver 查詢、GPU 名稱與 compute capability、Python／PyTorch／CUDA 版本、實際 ONNX session provider、模型載入與 Frontend／LLM／Flow／HiFT 的裝置、dtype、同步後耗時、峰值 VRAM allocated／reserved 與 Windows process RAM working set。`full_rtf` 定義為固定 TN 耗時加文字 Frontend、完整模型推論、WAV 寫入，再除以音訊長度；一次性模型／prompt 初始化另列。成功時 WAV 必須是 22050 Hz、長度大於零、有限數值且非靜音。單句成功只建立相容性證據；效能代表性及語音品質仍需人工審查，不能據此宣稱模型在 Windows 上全面可用。

本文件保留原 P0-B3-B2-D 單句探針與基準 HEAD 的歷史契約。後續 MVP 連續測試已另見 [Windows 部署與驗證](../windows-deployment.md)：單句通過後直接執行 16 句及完整 SRT，不需逐階段程式碼審查。新流程不修改模型演算法、不導入半精度，也不繼續 Hybrid MPS 研究。
