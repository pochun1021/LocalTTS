# 服務架構、設定與錯誤排除

## 目前資料流

```text
同機 Web UI／程式 → 127.0.0.1:<port> → localtts.web.Handler
                                    → Workflow（全域一槽、記憶體狀態與 WAV）
                                    → parse_srt → render → LazyEngine
                                    → AutoFallback → BreezyVoice（CUDA 優先／受控 CPU）
```

`scripts/localtts.py` 是 CLI 與服務入口；`localtts/web.py` 使用標準庫 HTTP server，提供 UI 與本機 HTTP 工作流程。`localtts/core.py` 驗證 SRT、逐段合成並依時間軸輸出完整 WAV；`localtts/breezyvoice.py` 載入固定模型資產與實作裝置選擇。Web UI 位於 `localtts/static/`。服務不使用資料庫、外部佇列或物件儲存；上傳 bytes 只在請求與工作執行期間使用，完成 WAV 保留在記憶體。單一背景 daemon thread 執行目前工作，HTTP request thread 可同時服務狀態查詢。

## 現有設定

| 項目 | 現況 | 來源 |
| --- | --- | --- |
| 啟動 | `python scripts/localtts.py serve --device auto --experimental-candidate --port 8765`；Windows 用 `scripts/start_windows_webui.ps1` | CLI／部署腳本 |
| 綁定位址 | 固定 `127.0.0.1`，只有 `--port` 可調 | `localtts/web.py` |
| 模型路徑 | `--assets`，預設 `models/breezyvoice-p0b2` | `scripts/localtts.py` |
| 裝置 | `--device auto`（預設）、`cuda:0`、`cpu` | `scripts/localtts.py` |
| 候選聲線 | `serve` 必須加 `--experimental-candidate` | `scripts/localtts.py` |
| 輸入／時長／工作數 | 1 MiB、10 分鐘、一件執行中工作；目前為程式常數，沒有 CLI 設定 | `localtts/web.py` |
| 結果保留 | 完成／失敗後 3600 秒；由狀態／下載請求觸發清理；沒有磁碟結果檔 | `localtts/web.py` |
| 離線設定 | Windows 啟動腳本只在該行程設定 `HF_HUB_OFFLINE=1`、`TRANSFORMERS_OFFLINE=1` 與使用者可寫快取 | `scripts/start_windows_webui.ps1` |

Windows 腳本把 venv、套件快取與模型放在專案 `models/`，測試 JSON／WAV／console log 放在 `outputs/`。設定環境變數只影響啟動行程，沒有登錄檔、系統環境變數或防火牆變更。安裝與證據路徑詳見 [Windows 指南](windows-deployment.md)。目前沒有服務設定檔、背景服務管理器、TLS、遠端 API 帳號或多實例協調。

## 錯誤排除

| 症狀 | 檢查與處理 |
| --- | --- |
| 無法從另一台電腦連線 | 現行服務只綁 `127.0.0.1`，這是設計限制；不要以開防火牆或改 Host header 當成支援。跨主機能力需另行設計。 |
| `403 Forbidden` | 請求 Host 須為 `127.0.0.1` 與實際埠；POST 需本次服務由 `GET /` 取得的 token。服務重啟後重新取得。 |
| `400`／`409` | 400 檢查原始 UTF-8 SRT、1 MiB、10 分鐘與字幕格式；409 表示目前已有生成工作，等待狀態完成後再送。 |
| `404 No completed WAV` | 只在 `state=done` 後下載；失敗、尚未完成、被新工作取代或 TTL 清理都不能下載。 |
| 長時間 `running` | 查看 `/status` 的 `processed/total`；首次模型載入可能較慢。服務沒有自動取消或 Job 逾時；保留 console log，並由呼叫端設定等待期限。 |
| `failed`／模型載入錯誤 | 查看 `/status.errors`、服務 console log、模型路徑與模型準備紀錄。`LazyEngine` 會記住載入錯誤；修復資產後須重啟服務。 |
| CUDA 失敗或使用 CPU | 查看 `/status.device`、`device_events`，以及部署 `results/cuda-smoke.json`。`auto` 只對特定不支援算子回退；其他 CUDA 錯誤不會偽裝為 CPU 成功。 |
| SRT 超時但沒有 WAV | 查看 `/status.overflows`、`errors`；完整成功才提供下載。不要把 202 當成完成。 |

Windows 實機 CUDA、長篇負載、跨主機安全性與斷網運作尚未經本文件驗證。既有 Mac 實測與聲學限制見[評估紀錄](evaluations/mac-mvp.md)。
