# 服務架構、設定與錯誤排除

## 目前資料流

```text
同機 Web UI → FastAPI 舊路徑 → StoreWorkflow（UI 單槽） ┐
v1 呼叫端 → FastAPI /v1/jobs → API key／所有權檢查     ├→ JobStore／SQLite／唯一 Worker
                                                     └→ ServiceEngine → parse_srt／render → BreezyVoice
```

`scripts/localtts.py serve` 只啟動單槽 UI；`localtts.service_api` 設定 key、資料目錄及容量後同時提供 UI 與 v1 Job API。舊 `localtts.web` Handler 保留作回歸基線，預設服務改由 FastAPI 承接。`localtts/core.py` 驗證 SRT、逐段合成並依時間軸輸出完整 WAV；`localtts/breezyvoice.py` 載入固定模型資產與實作裝置選擇。Web UI 位於 `localtts/static/`。JobStore 以 SQLite 及本機檔案保存工作，單一 Worker 序列推論，維護執行緒處理期限與清理。沒有外部佇列或物件儲存。

## 現有設定

| 項目 | 現況 | 來源 |
| --- | --- | --- |
| 啟動 | `python scripts/localtts.py serve --device auto --experimental-candidate --port 8765`；Windows 用 `scripts/start_windows_webui.ps1` | CLI／部署腳本 |
| 綁定位址 | 預設 `127.0.0.1`；Service API 非 loopback 需明確 `--enable-remote`、TLS、key 及 limits | `localtts/service_api.py` |
| 模型路徑 | `--assets`，預設 `models/breezyvoice-p0b2` | `scripts/localtts.py` |
| 裝置 | `--device auto`（預設）、`cuda:0`、`cpu` | `scripts/localtts.py` |
| 候選聲線 | `serve` 必須加 `--experimental-candidate` | `scripts/localtts.py` |
| 輸入／時長／工作數 | 舊 UI 為 1 MiB、10 分鐘及單一 UI 工作槽；v1 API 容量由操作者提供 limits JSON，正式數值待 Windows 實測核准 | `localtts/ui_store.py`、`localtts/job_store.py` |
| 結果保留 | UI-only 預設 3600 秒；v1 API 依 limits JSON 保留並週期清理，WAV 在使用者可寫資料目錄 | `localtts/service_api.py`、`localtts/job_store.py` |
| 離線設定 | Windows 啟動腳本只在該行程設定 `HF_HUB_OFFLINE=1`、`TRANSFORMERS_OFFLINE=1` 與使用者可寫快取 | `scripts/start_windows_webui.ps1` |

Windows 腳本把 venv、Service API 套件 overlay、套件快取與模型放在專案 `models/`，測試 JSON／WAV／console log 放在 `outputs/`。設定環境變數只影響啟動行程，沒有登錄檔、系統環境變數或防火牆變更。安裝與證據路徑詳見 [Windows 指南](windows-deployment.md)。遠端 TLS 與文件 Basic 認證須明確啟用；沒有背景服務管理器或多實例協調，同一資料目錄的第二個行程會被鎖拒絕。

## 錯誤排除

| 症狀 | 檢查與處理 |
| --- | --- |
| 無法從另一台電腦連線 | 預設只綁 `127.0.0.1`；遠端模式需明確指定 IP、TLS 與呼叫端憑證。程式不會改防火牆；實際跨主機仍待驗收。 |
| `403 Forbidden` | 請求 Host 須為 `127.0.0.1` 與實際埠；POST 需本次服務由 `GET /` 取得的 token。服務重啟後重新取得。 |
| `400`／`409` | 400 檢查原始 UTF-8 SRT、1 MiB、10 分鐘與字幕格式；409 表示目前已有生成工作，等待狀態完成後再送。 |
| `404 No completed WAV` | 只在 `state=done` 後下載；失敗、尚未完成、被新工作取代或 TTL 清理都不能下載。 |
| 長時間 `running` | 查看 `/status` 的 `processed/total` 或 v1 Job 狀態；首次模型載入可能較慢。JobStore 按所設定的執行期限在安全邊界處理逾時，呼叫端仍須設定等待期限。 |
| `failed`／模型載入錯誤 | 查看 `/status.errors`、v1 Job 錯誤碼、服務 console log、模型路徑與模型準備紀錄；修復資產後重啟服務。 |
| CUDA 失敗或使用 CPU | 查看 `/status.device`、`device_events`，以及部署 `results/cuda-smoke.json`。`auto` 只對特定不支援算子回退；其他 CUDA 錯誤不會偽裝為 CPU 成功。 |
| SRT 超時但沒有 WAV | 查看 `/status.overflows`、`errors`；完整成功才提供下載。不要把 202 當成完成。 |

Windows 實機 CUDA、長篇負載、跨主機安全性與斷網運作尚未經本文件驗證。既有 Mac 實測與聲學限制見[評估紀錄](evaluations/mac-mvp.md)。
