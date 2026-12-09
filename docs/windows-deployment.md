# Windows CUDA 部署與驗證（一般使用者）

在使用者可寫入的目錄（例如 `%USERPROFILE%\LocalTTS`）放置本專案，並以一般 PowerShell 視窗執行。Windows 主機不需要 Codex、系統管理員權限、SSH Server 或系統級 CUDA Toolkit。必要的既有工具為 NVIDIA 驅動程式（`nvidia-smi`）、Git 及以「Install just for me」安裝的 Python 3.10（`py -3.10`）。腳本會檢查這些工具；缺少時會明確停止。預設安裝 PyTorch／torchaudio `2.7.1` 的官方 CUDA 12.8 Windows wheel；可依現有驅動與 GPU 相容性，參照 [PyTorch 官方安裝選擇器](https://pytorch.org/get-started/locally/)指定其他官方 wheel 版本。不得使用 CUDA 11.8 wheel。

## 部署及連續測試

在專案根目錄執行：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\deploy_windows_mvp.ps1
```

`-ExecutionPolicy Bypass` 只作用於這個 PowerShell 行程；腳本不寫入系統環境變數、登錄檔、執行原則或防火牆。也可傳入 `-TorchVersion`、`-TorchIndexUrl` 選擇其他官方 CUDA wheel，以及 `-OutputDir 'outputs/my-run'` 指定新的證據目錄；已存在的目錄會被拒絕，避免覆寫。安裝失敗後保留現有 venv 與紀錄供診斷，不自動刪除。

腳本在專案的 `models/` 下建立 venv、pip 快取、Hugging Face 快取及固定 revision 的 BreezyVoice 程式與模型。這些路徑皆須由目前使用者可寫；模型權重不提交 Git。PyTorch 的 CUDA runtime 由 wheel 提供，使用現有 NVIDIA 驅動，不安裝系統級 Toolkit。模型準備器核對既有基準的模型及參考音訊 SHA256。現有 venv 會檢查 Python、PyTorch、torchaudio 的版本與依賴一致性，再重用。

準備完成後，腳本在獨立 overlay 安裝 Service API 套件，不變更已可運作的模型 venv；接著分別執行明確 `cuda:0`、`auto`、強制 CPU 的單句、固定 16 句及四段 SRT，並以真實 HTTP Client 驗證 `auto` 與 CPU 的文字／SRT Job。原生 CUDA 失敗時保留對應 JSON，繼續測 `auto`；若 `auto` 也失敗才停止。只有辨識到不支援的 CUDA 算子才會以新的純 CPU 模型回退；其他 CUDA 錯誤應失敗。檢查 JSON 的 `actual_device` 與 `device_events`，強制 CPU 成功不等於 Fallback 或原生 CUDA 通過。

每次執行會建立 `outputs/windows-mvp-<時間>/`，其中有 `deploy-console.txt`、`pip-freeze.txt`，以及 `results/` 下各階段的 JSON、WAV、`console.txt`、`git-head.txt`。JSON 包含逐句時間、RTF、記憶體與 VRAM 峰值、WAV SHA256；SRT 的 `timeline` 記錄前導靜音、裁切量及時間偏差。聲學對齊、台灣華語品質、實際斷網推論與瀏覽器互動仍須在 Windows 實機檢查；未執行前維持 `NOT_RUN`。

## 啟動本機 Web UI

部署完成後在專案根目錄執行：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows_webui.ps1
```

開啟 `http://127.0.0.1:8765/`。`serve` 使用 `--device auto --experimental-candidate`，保留 GPU First、受控 CPU Fallback 與未核准候選聲音的明示限制。UI 只監聽本機；上傳 SRT 後可觀察已處理／總段落／超時數及下載 WAV。啟動腳本將 console transcript 存於新的 `outputs/windows-webui-<時間>/`。如需驗證緊湊字幕，使用 `tests/fixtures/tts_zh_tw.srt`，並保存瀏覽器操作與音訊抽聽結果。

Web UI 現由 FastAPI 承接，與 v1 API 共用 JobStore Worker；舊 `/status`、`/download` 仍只看 UI 工作。[API Integration Guide](api-integration.md) 記錄 v1 Job API，需獨立 API key、資料目錄及容量設定。此 Web UI 腳本只監聽本機。跨主機模式的程式功能仍需實際跨主機驗收，模型／聲線權利未核准前不可公開部署；不要為了連線而自動修改防火牆。故障判斷與設定見[架構與錯誤排除](service-architecture.md)。

## RTX 5080 Laptop 完整證據回收

以下指令在目標 Windows 主機的專案根目錄、一般使用者 PowerShell 執行。先確認已取得部署候選 commit，執行 `git status --short --branch` 與 `git rev-parse HEAD`，記下實際版本；每次使用新目錄，避免覆寫舊結果。

```powershell
$run = "outputs/windows-mvp-$(Get-Date -Format yyyyMMdd-HHmmss)"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\deploy_windows_mvp.ps1 -OutputDir $run
if ($LASTEXITCODE -ne 0) { throw 'Windows deployment failed; retain the output directory' }
```

部署腳本先完成 Python／驅動／模型資產與套件檢查，再跑原生 CUDA、`auto`、CPU 及真實 Service API。檢查 `requested_device`、`actual_device`、`device_events`、逐句 RTF、RAM／VRAM 及 SRT `timeline`。`auto` 選到 CUDA 才能記 GPU First 實測；只有不支援 CUDA 算子實際觸發 `fallback` 事件且結果為 CPU，才能記 CPU Fallback PASS。若沒有實際觸發，該項維持 `NOT_RUN`。

Service API 驗證器用獨立 HTTP Client 經 loopback 提交文字與四段 SRT、輪詢 Job、下載並解碼 WAV；其暫存 API key 與 Job 資料在測試結束後清理，報告不包含原始 key。持續運作的 Service API 需由操作者在私有目錄準備 key 與 limits JSON，並明確提供資料目錄；參見[整合指南](api-integration.md)。本機啟動範例：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows_service_api.ps1 -DataDir .\outputs\private-jobs -KeysFile .\private\keys.json -LimitsJson .\private\limits.json
```

若需驗證遠端模式，須明確提供 `-EnableRemote -BindHost <已核准的 IP> -TLSCert <憑證> -TLSKey <私鑰>`；服務會拒絕缺少 TLS 或 key 設定的非 loopback 啟動。這不會自動修改防火牆。只有憑證、對端網路與權利均獲核准後，才於受控網路進行跨主機驗收。輪替憑證時先停止服務，原子更換憑證／私鑰檔後重啟；輪替 API key 時先建立新呼叫端 key、切換客戶端，再撤銷舊 hash。不要把原始 key 放進命令列、URL、證據 ZIP 或日誌。服務停止後保留資料目錄，先備份 `jobs.sqlite3`、`*.input`、`*.wav` 再更換版本；執行中的 Job 重啟後會標記 `interrupted`，queued 會依序恢復，完整 done WAV 會再次核對。回復舊版前先處置已接受 Job，避免舊版讀取新 schema。

在另一個 PowerShell 視窗啟動 Web UI。在目標機瀏覽器開啟 `http://127.0.0.1:8765/`，上傳 `tests/fixtures/tts_zh_tw_mvp.srt`，保存進度與完成畫面截圖；下載 WAV，抽聽四段並記錄起點、清晰度及異音。CLI JSON 不能代替瀏覽器操作與人工抽聽結論。

```powershell
$ui = "outputs/windows-webui-$(Get-Date -Format yyyyMMdd-HHmmss)"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows_webui.ps1 -OutputDir $ui
```

完成後以 Ctrl+C 停止 UI，再回到專案根目錄封存。把 UI 截圖、下載 WAV 與抽聽紀錄放入 `$ui`；在封存視窗把 `$ui` 設為實際目錄名。ZIP 只包含證據目錄，不包含模型權重、API key 或 overlay。以 USB 或既有受控傳檔方式將 ZIP 與 SHA256 回傳 Mac 審查。

```powershell
$zip = "windows-evidence-$(Get-Date -Format yyyyMMdd-HHmmss).zip"
Compress-Archive -Path $run,$ui -DestinationPath $zip
Get-FileHash $zip -Algorithm SHA256
```
