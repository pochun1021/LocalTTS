# Tasks

執行順序：先完成 Mac 可開發及驗證的 D／E 功能、Mac 整合回歸與 Windows 部署候選；Windows CUDA／CPU、真實跨主機及 Windows Web UI 證據於部署後集中回收，未執行者維持 NOT_RUN／BLOCKED。Security Hardening 暫停，不以其作受控功能開發前置條件。

## Phase A — API 基礎（本次實作範圍）

- [x] A1 固定現行 loopback HTTP／Web UI 與推論回歸測試基線，保存測試結果；不得更改既有推論介面、啟動腳本或 `serve` 行為。
- [x] A2 新增獨立 FastAPI／Uvicorn 服務入口，預設只綁 `127.0.0.1`，提供 `/v1/health`、404 版本錯誤、自動 `/openapi.json` 與可離線載入資產的 `/docs`；OpenAPI 只列已實作路由，暫無 Job 路由、SQLite 或 Worker。
- [x] A3 用獨立 HTTP Client 經 loopback 驗證健康檢查、未知版本、OpenAPI 與 Swagger 資產；執行相關單元及既有回歸測試，清楚標示這不是推論、容量或 Windows CUDA 驗收。

## Phase B — Job 管理

- [x] B1 增加使用者可寫資料目錄、SQLite Job／所有權／FIFO 佇列、輸入與 WAV 檔案、單一實例鎖及原子完成；以假引擎測試多呼叫端同時提交、容量滿、工作隔離與單一 Worker。
- [x] B2 實作 queued／running／cancel_requested／done／failed／cancelled／expired 轉移、排隊與執行期限、取消競態、terminal 保留與 tombstone 清理；測試 202／200／409、410→404、斷線與無部分 WAV。
- [x] B3 實作重啟恢復：queued 依原順序接續、running／cancel_requested 變 `interrupted` failed、done WAV 核對、孤兒及暫存檔清理、多實例拒絕；用重啟測試驗證。

## Phase B-R1 — Conditional NO-GO 修正與重驗

- [x] B-R1.1 以獨立維護排程讓 queued 逾時及週期清理不受長時間推論阻塞，仍僅有單一推論 Worker；儲存與清理異常不得讓執行緒無聲退出，提供健康狀態與受控診斷。
- [x] B-R1.2 下載及重啟時驗證 WAV 完整性，恢復 queued 時驗證輸入完整性；異常資料不得下載或繼續執行。
- [x] B-R1.3 修正 FIFO 併發測試順序假設及 unittest discover 匯入路徑，加入清理／儲存異常、真實子行程中斷恢復與多行程鎖測試，保留既有回歸證據。
- [x] B-R1.4 在隔離 venv 驗證安全且相容的 FastAPI／Starlette／Pydantic／BreezyVoice 依賴組合，保存版本鎖定與 pip check 證據，不改現有模型環境；完成回歸及 OpenSpec strict validation。

## Phase C — 本機認證與推論整合

- [x] C-P0 Functional Gate：沿用現有可運作的模型環境與既有鎖定，完成真實 BreezyVoice CPU 單句、固定 16 句及 SRT 回歸，對照 Mac CPU 基線；分別記錄 PASS／FAIL／PARTIAL，不以 Security FAIL 阻斷受控地端 C0–C2 開發。原 C-P0、R1、R2 及 R3 嘗試證據均保留；R3 依賴升級與漏洞修補暫停，不將既有 Security FAIL 改判 PASS。

- [x] C0 在本機 v1 API 加入每呼叫端獨立高熵 API key、雜湊儲存與所有權授權；提交、查詢、取消及下載都先認證，其他呼叫端的 Job 回 404。此關卡先於 Job HTTP 路由啟用。

- [x] C1 以 `/v1/jobs/text` 與 `/v1/jobs/srt` 接入既有引擎、SRT 解析／時間軸及 WAV 格式；補上按 ID 狀態、取消及音訊下載，HTTP schema／錯誤／OpenAPI 契約與假引擎測試一致。
- [x] C2 對每件工作記錄請求裝置、實際裝置、元件裝置、Fallback 事件與受控原因；測試不支援 CUDA 算子回退及其他 CUDA 失敗，保留原始證據而不把 CPU 完成標為 CUDA 通過。
- [ ] C3 依獨立 Windows CUDA／CPU 實測與整合需求核准文字、長篇 SRT、佇列、磁碟與期限數值；未核准前不提高既有 SRT 限制，不以假引擎效能作實測結論。Windows CUDA 部署驗證可獨立先行。

## MVP 驗收關卡（彼此獨立）

- [ ] G-F Functional：固定 16 句、四段 SRT、GPU First／CPU Fallback 及 C0–C2 的完整獨立 HTTP Client 驗收各有真實結果；假引擎、Mac CPU、Windows CUDA／CPU 證據分列，未測項不得標 PASS。
- [ ] G-P Performance：以現有固定樣本記錄生成時間、RTF、RAM／VRAM、SRT 對齊及裝置；Mac 與 Windows 分別判定，門檻未核准時記 PARTIAL，不用功能成功代替效能通過。
- [ ] G-S Security：保留 C-P0／R1／R2／R3 的安全失敗及稽核結果為 FAIL；受控 loopback 地端 MVP 開發可繼續，正式安全驗收及模型／聲線權利未通過前不得對外公開部署。開發期間若發現可直接利用的重大漏洞，優先修補並回歸，不等待 hardening。

## Phase D — Web UI 遷移

- [x] D1 讓 FastAPI 承接現行 UI／靜態檔／`POST /jobs`／`GET /status`／`GET /download`，保持原 Host、token、狀態碼／body／header、單一 UI 工作槽與瀏覽器契約；舊路徑只顯示 UI 工作，且只接受 loopback peer。
- [x] D2 UI 與 v1 API 共用唯一 Worker，測試同時提交、容量競爭、錯誤及資料隔離；執行既有 HTTP、瀏覽器與推論回歸測試後才切換預設 `serve` 入口。

## Phase E — 跨主機安全與整合驗證

- [x] E1 遠端 v1 API 需明確啟用、TLS 與受認證的 `/docs`／`/openapi.json`，沿用 Phase C 的每呼叫端 API key 與所有權授權。測試偽造 Host、跨客戶存取、缺 TLS／憑證與密鑰不落日誌。
- [ ] E2 以獨立於 UI 的 HTTP Client 行程經真實 HTTP 完成文字及 SRT 提交、各自 ID 輪詢、WAV 解碼、多呼叫端隔離、取消、重啟與跨主機 TLS 驗收；分列假引擎、真實模型及 Windows CUDA 證據，不以內部函式呼叫替代。
- [ ] E3 更新 API、設定、憑證輪替、清理及 Windows 非管理員部署指南，驗證使用者可寫目錄與回復程序，不自動更動系統權限或防火牆；模型／參考聲線權利核准前不宣稱正式對外可用。

E2 的 Mac 獨立 HTTP 真實模型與 TLS loopback 已驗證；實際跨主機 TLS、Windows CUDA 仍待執行，因此 E2 未勾選。E3 的指南與部署候選腳本已備妥，Windows 一般使用者的可寫目錄及回復程序仍待實機驗證，因此 E3 未勾選。

## MVP 功能完成後 — Security Hardening

- [ ] H1 在隔離候選環境集中處理 R3 依賴升級、已知漏洞與可利用性，保存原鎖定、所有舊版稽核及試驗證據；不得覆寫基線或直接變更現有可運作模型環境。
- [ ] H2 對修補組合重跑固定 16 句、SRT、Windows CUDA／CPU Fallback、Service API HTTP 與安全回歸；正式 Security Gate 依完整證據重新判定，未通過前維持 FAIL 且不公開部署。
