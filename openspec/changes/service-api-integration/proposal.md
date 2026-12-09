# Proposal

## Why

LocalTTS 要作為地端 TTS Service 供其他系統呼叫。現有標準庫 HTTP Server 只有一個全域記憶體工作，沒有文字生成、獨立 Job ID、持久化或可安全啟用的跨主機存取；手工 OpenAPI 也不會隨路由自動更新。這些限制使多個呼叫端無法可靠地查詢及下載自己的長時間工作。

## Changes

- 2026-12-09 調整 MVP 順序：暫停 C-P0-R3 依賴升級及漏洞修補，保留 C-P0／R1／R2 與 R3 試驗證據；Functional、Performance、Security Gate 分開判定。既有 Security FAIL 維持 FAIL，但不全面阻斷受控地端 MVP 的 C0–C2 與 HTTP 驗收。MVP 功能完成後另行 Security Hardening；可直接利用的重大漏洞仍即時優先處理，正式安全驗收前不公開部署。
- 後續順序改為 Mac 先行：完成 Phase D／E 可在 Mac 實作及驗證的功能、整合回歸與部署腳本，再形成 Windows 候選 commit；Windows CUDA／CPU、真實跨主機與 Windows UI 驗收集中於部署後，未執行者維持 NOT_RUN／BLOCKED，不作開發前置條件。

- 分階段以 FastAPI 及 ASGI server 建立 Service API，再遷移現有 `ThreadingHTTPServer` 傳輸層。由實際路由及 schema 自動提供 `/openapi.json` 與 `/docs`（Swagger UI）；新 API 以 `/v1` 為唯一版本前綴，既有本機 Web UI 路徑、回覆與測試契約保持相容。
- 提供文字及 SRT 兩種非同步提交、不可猜測的獨立 Job ID、按 ID 狀態查詢、成功 WAV 下載及取消。SRT 沿用既有解析、時間軸、完整 WAV 與錯誤語意；文字使用既有推論引擎，輸出單聲道 PCM16 WAV，不施加 SRT 時間窗。
- 以本機 SQLite 保存 Job、所有權與佇列狀態，以使用者可寫的本機目錄保存輸入與完成 WAV；單一推論 Worker 序列處理工作，明確定義狀態轉移、容量、併發隔離、逾時、取消、重啟恢復、保留及清理，並於狀態呈現實際推論裝置與 Fallback 原因。
- 預設只監聽 localhost。跨主機模式須明確啟用，並具備獨立呼叫端認證、Job 所有權檢查及 TLS；現有 UI token 不作外部 API 憑證。
- 保留 GPU First、受控 CPU Fallback、Local First、離線生成及 Windows 非管理員權限部署。Mac 功能與腳本完成後才統一進行 Windows CUDA 部署驗證。
- 實作依序分為 Phase A API 基礎、B Job 管理、C 推論整合、D Web UI 遷移、E 跨主機安全與獨立 HTTP Client 整合驗收；A、B、B-R1、C0–C2 已有 Mac 證據，D／E 的 Mac 可驗證範圍先完成，Windows 與實際跨主機證據之後補齊；hardening 仍獨立驗收。

## Capabilities

### New Capabilities

- `service-job-api`: 文字與 SRT 非同步工作、隔離、狀態、WAV、容量及生命週期。
- `service-access-control`: 明確啟用的跨主機連線、認證與傳輸安全邊界。

### Modified Capabilities

無；目前沒有已歸檔主規格。進行中的 `local-tts-mvp` Web UI、推論及 WAV 契約須保持相容。

## Impact

實作影響 HTTP 入口、服務啟動與設定、Job 管理及本機儲存、HTTP／瀏覽器測試、OpenAPI 與部署文件。FastAPI 與 ASGI server 是本機依賴；不引入 Redis、Celery、Docker、雲端推論或新模型。模型／參考聲線權利與跨主機正式啟用仍需人工核准。功能與安全驗收按各自證據記錄，不因程式已提交就宣稱正式可用。
