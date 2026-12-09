# Tasks

## 1. 限制與相容性基準

- [ ] 1.1 以現行 HTTP／Web UI 測試固定 loopback、Host 與 token、單件 UI 工作、狀態碼／body／header、錯誤、完整 WAV 及 GPU First／CPU Fallback 契約；保存結果，後續框架切換不得改變既有測試契約。
- [ ] 1.2 以獨立 Windows CUDA／CPU 驗證結果及整合需求，量測較長 SRT、文字、排隊、RAM／VRAM、磁碟與失敗情形，核准輸入、佇列、執行、保留與磁碟限制；未完成前不提高現有 SRT 上限。Windows CUDA 部署驗證可先行，不等待本提案。

## 2. Job 管理與版本端點

- [ ] 2.1 加入使用者可寫目錄中的 SQLite Job／所有權／佇列資料及輸入、WAV 檔案儲存；用交易、單一實例鎖與原子發布實作完整結果。測試重啟後 queued 恢復、running 中斷、孤兒檔案清理及失敗無部分下載。
- [ ] 2.2 加入有界佇列與單一推論 Worker，保留 GPU First／受控 CPU Fallback；以多呼叫端併發、容量滿、磁碟限制與裝置事件測試驗證順序、資源上限及隔離。
- [ ] 2.3 以 FastAPI／Uvicorn 承接 HTTP 入口；新增版本化文字 JSON 與 SRT bytes 提交、按 ID 查詢、取消及 WAV 下載，讓 `/openapi.json` 與 `/docs` 由路由／schema 自動提供且 Swagger UI 資產可離線載入。以契約測試核對狀態、錯誤、認證、OpenAPI 路徑與 22,050 Hz 單聲道 PCM16 WAV；文字與 SRT 使用既有引擎，SRT 保留時間軸契約。
- [ ] 2.4 加入排隊／執行期限、queued 與 running 取消、結果保留及啟動／週期性清理；以逾期、取消、斷線、重啟及檔案清理測試驗證不遺留可下載的部分音訊。
- [ ] 2.5 讓現行 Web UI 路徑共用唯一 Worker 且保持原操作流程與單一 UI 工作槽；舊 `/status`、`/download` 只對應 UI 工作。以瀏覽器與 HTTP 回歸測試驗證進度、失敗、下載、Host／peer 檢查及 UI／API 同時提交。

## 3. 跨主機安全與部署

- [ ] 3.1 在本機與跨主機版本 API 加入每呼叫端獨立 API key 雜湊、Job 所有權及安全錯誤回覆；跨主機模式另需明確啟用與 TLS 憑證／私鑰，並保護 `/docs`、`/openapi.json`。測試無效憑證、跨客戶查詢／取消／下載、偽造 Host、缺 TLS、預設 loopback 及密鑰不落日誌。
- [ ] 3.2 更新 API、Swagger、設定、憑證輪替、資料保留及 Windows 一般使用者部署指南；不自動變更系統權限、SSH、登錄檔或防火牆。以非管理員權限實機啟動、本機資料目錄、連線與回復步驟驗證。
- [ ] 3.3 完成模型／參考聲線權利與預定使用情境的人工核准後，再進行外部連線驗收；保存核准與實機 API／音訊證據，未核准維持跨主機功能不可對外宣稱可用。先行 Windows CUDA 部署驗證的結果單獨記錄，不視為本提案 API 驗收。
