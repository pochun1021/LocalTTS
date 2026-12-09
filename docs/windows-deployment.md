# Windows CUDA 部署與驗證（一般使用者）

在使用者可寫入的目錄（例如 `%USERPROFILE%\LocalTTS`）放置本專案，並以一般 PowerShell 視窗執行。Windows 主機不需要 Codex、系統管理員權限、SSH Server 或系統級 CUDA Toolkit。必要的既有工具為 NVIDIA 驅動程式（`nvidia-smi`）、Git 及以「Install just for me」安裝的 Python 3.10（`py -3.10`）。腳本會檢查這些工具；缺少時會明確停止。預設安裝 PyTorch／torchaudio `2.7.1` 的官方 CUDA 12.8 Windows wheel；可依現有驅動與 GPU 相容性，參照 [PyTorch 官方安裝選擇器](https://pytorch.org/get-started/locally/)指定其他官方 wheel 版本。不得使用 CUDA 11.8 wheel。

## 部署及連續測試

在專案根目錄執行：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\deploy_windows_mvp.ps1
```

`-ExecutionPolicy Bypass` 只作用於這個 PowerShell 行程；腳本不寫入系統環境變數、登錄檔、執行原則或防火牆。也可傳入 `-TorchVersion`、`-TorchIndexUrl` 選擇其他官方 CUDA wheel，以及 `-OutputDir 'outputs/my-run'` 指定新的證據目錄；已存在的目錄會被拒絕，避免覆寫。安裝失敗後保留現有 venv 與紀錄供診斷，不自動刪除。

腳本在專案的 `models/` 下建立 venv、pip 快取、Hugging Face 快取及固定 revision 的 BreezyVoice 程式與模型。這些路徑皆須由目前使用者可寫；模型權重不提交 Git。PyTorch 的 CUDA runtime 由 wheel 提供，使用現有 NVIDIA 驅動，不安裝系統級 Toolkit。模型準備器核對既有基準的模型及參考音訊 SHA256。現有 venv 會檢查 Python、PyTorch、torchaudio 的版本與依賴一致性，再重用。

準備完成後，腳本依序執行明確 `cuda:0` 單句 smoke、固定 16 句 benchmark、四段完整 SRT。原生 CUDA smoke 失敗時保留 `cuda-smoke.json`，再依既有 `auto` 契約嘗試 smoke、benchmark、SRT。只有辨識到不支援的 CUDA 算子才會以新的純 CPU 模型回退；其他 CUDA 錯誤會停止。檢查 JSON 的 `actual_device` 與 `device_events`，CPU 成功不等於原生 CUDA 通過。

每次執行會建立 `outputs/windows-mvp-<時間>/`，其中有 `deploy-console.txt`、`pip-freeze.txt`，以及 `results/` 下各階段的 JSON、WAV、`console.txt`。把整個目錄複製回 Mac 審查。JSON 包含逐句時間、RTF、記憶體與 VRAM 峰值、WAV SHA256；SRT 的 `timeline` 記錄前導靜音、裁切量及時間偏差。聲學對齊、台灣華語品質、實際斷網推論與瀏覽器互動仍須在 Windows 實機檢查；未執行前維持 `NOT_RUN`。

## 啟動本機 Web UI

部署完成後在專案根目錄執行：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows_webui.ps1
```

開啟 `http://127.0.0.1:8765/`。`serve` 使用 `--device auto --experimental-candidate`，保留 GPU First、受控 CPU Fallback 與未核准候選聲音的明示限制。UI 只監聽本機；上傳 SRT 後可觀察已處理／總段落／超時數及下載 WAV。啟動腳本將 console transcript 存於新的 `outputs/windows-webui-<時間>/`。如需驗證緊湊字幕，使用 `tests/fixtures/tts_zh_tw.srt`，並保存瀏覽器操作與音訊抽聽結果。

同機程式可按 [API Integration Guide](api-integration.md) 呼叫現有 HTTP 端點；[API Reference](api-reference.md) 記錄舊 Web UI 端點的 schema 與限制。受控 loopback v1 多 Job API 另須明確提供呼叫端 API key、資料目錄及容量設定，見[整合指南](api-integration.md)。此 Windows Web UI 腳本沒有 `--host` 或遠端認證設定，其他電腦不能直接連線。跨主機 Service API、Windows CUDA 實機及權利核准仍待驗收；不要為了連線而修改防火牆或公開現有 loopback 服務。故障判斷與設定見[架構與錯誤排除](service-architecture.md)。
