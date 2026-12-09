# Spec Delta

## Purpose

在保留本機安全預設的前提下，讓經核准的外部系統以明確啟用、可驗證且受保護的通道連線地端 TTS Service，避免將現有 Web UI token 誤作正式認證。

## ADDED Requirements

### Requirement: 明確啟用跨主機服務
系統 SHALL 預設綁定 `127.0.0.1` 且只接受同機連線。跨主機監聽 SHALL 需要操作者明確設定；未設定獨立呼叫端認證或 TLS 憑證／私鑰時 SHALL 拒絕啟用跨主機服務。舊 Web UI 路徑 SHALL 只接受 loopback peer，不以可偽造的 Host header 判定來源。Windows 部署 SHALL 可由一般使用者在其可寫目錄及非特權埠執行，不自動要求管理員權限或改動防火牆。

#### Scenario: 預設啟動
- **WHEN** 操作者沒有指定跨主機設定
- **THEN** 服務僅能由同機呼叫端連線

#### Scenario: 缺少安全設定
- **WHEN** 操作者要求跨主機監聽但未完成必要認證或傳輸保護設定
- **THEN** 服務拒絕以跨主機模式啟動並說明缺少的設定

#### Scenario: 偽造本機 Host
- **WHEN** 跨主機呼叫端以 `Host: 127.0.0.1` 請求舊 Web UI 路徑
- **THEN** 服務仍拒絕該請求，不提供 UI token、狀態或 WAV

### Requirement: 呼叫端身分與工作隔離
Phase C 開放 Job HTTP 路由前，本機版本 API SHALL 驗證每個呼叫端獨立的高熵 API key，僅保存其雜湊，並限制其可存取的工作；Phase E 跨主機模式 SHALL 沿用相同認證與所有權機制。未授權提交、狀態查詢、取消與 WAV 下載 SHALL 被拒絕。查詢其他呼叫端 Job SHALL 不透露其存在。既有 Web UI token SHALL 不作版本 API 憑證。Phase E 跨主機模式的 OpenAPI 與 Swagger UI SHALL 以瀏覽器可用的 HTTP Basic challenge 驗證呼叫端 ID 與同一 API key，且不得在文件、URL 或日誌內嵌憑證。

#### Scenario: 未授權查詢
- **WHEN** 呼叫端查詢不屬於自己的 Job ID
- **THEN** 系統不揭露該工作的狀態、錯誤內容或音訊

#### Scenario: 未授權取消或下載
- **WHEN** 呼叫端以無效 API key 或別人的 Job ID 取消或下載
- **THEN** 系統拒絕操作，不更改工作狀態、不交付音訊，也不透露其他呼叫端資料

#### Scenario: 跨主機文件存取
- **WHEN** 未認證的遠端呼叫端請求 `/docs` 或 `/openapi.json`
- **THEN** 系統拒絕存取；已認證呼叫端可用 Swagger UI 的 API key 機制試用其獲准端點

### Requirement: 敏感資料處理
服務 SHALL 將 SQLite、待處理輸入、完成 WAV、TLS 私鑰與設定放在受控的使用者可寫路徑，拒絕呼叫端指定檔案路徑或以 Job ID 進行目錄穿越；一般日誌 SHALL 不記錄原始文字、SRT、生成音訊與認證密鑰。對外錯誤 SHALL 不暴露內部檔案路徑、堆疊或其他呼叫端資料。生成 SHALL 在預先備妥本機模型後不依賴雲端服務。

#### Scenario: 生成錯誤
- **WHEN** 模型載入或推論發生內部錯誤
- **THEN** 呼叫端收到可追蹤但不含敏感內容的錯誤，診斷資訊依受控紀錄規則保存

#### Scenario: 非管理員部署
- **WHEN** Windows 一般使用者以預先備妥的依賴與模型在本機啟動服務
- **THEN** 服務可在使用者可寫目錄保存 Job 與 WAV，不需安裝系統服務、提升權限或修改防火牆
