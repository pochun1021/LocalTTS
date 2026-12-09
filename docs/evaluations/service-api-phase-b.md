# Service API Phase B：Fake Engine 與依賴安全檢查

日期：2026-12-09。範圍：獨立內部 Job 管理器；沒有真實模型、Job HTTP 路由、Web UI 或 Windows CUDA 部署變更。所有容量與期限只由測試明確注入，不是正式預設值或效能驗收。

Phase B 審查後狀態為 **Conditional NO-GO**；後續修正與重驗另見 [Phase B-R1 證據](service-api-b-r1.md)。本頁保留原始測試與失敗紀錄。

## 依賴安全與相容性

| 項目 | 現況及判定 |
|---|---|
| FastAPI | `requirements-service.txt` 固定 0.109.0；目前進行的 Phase B 不使用表單或新增 HTTP 路由。GitHub 公告列表未顯示此版本適用的未撤回 FastAPI 專案公告；此結論不涵蓋其相依套件。 |
| Starlette | 實裝 0.35.1，落入多項公告範圍，包括[表單 DoS](https://github.com/advisories/GHSA-f96h-pmfr-66vw)、[URL 編碼表單限制未生效](https://github.com/advisories/GHSA-82w8-qh3p-5jfq)、[Windows StaticFiles UNC 路徑風險](https://github.com/advisories/GHSA-wqp7-x3pw-xc5r)及[Host header 路徑污染](https://github.com/advisories/GHSA-86qp-5c8j-p5mr)。現行服務沒有表單端點；Swagger UI 改由固定檔名白名單供應，避免使用受影響的 StaticFiles。仍須在 Phase C 開放 Job HTTP 路由前，先選定並驗證安全相容的依賴組合。 |
| Uvicorn | 固定 0.27.0.post1；GitHub Advisory Database 以該版本查詢未回傳直接公告。服務仍固定 loopback 且 `proxy_headers=False`。 |
| Swagger UI | 本機資產固定 `swagger-ui-dist` 5.9.0；以該版本查詢 GitHub Advisory Database 未回傳直接公告。只供應三個固定資產，不接受任意檔案名稱。 |
| BreezyVoice | 上游固定版 `models/breezyvoice-p0b2/source/requirements.txt` 指定 `fastapi==0.111.0`、`pydantic==2.7.0`，與本服務的 FastAPI 0.109.0 鎖定相衝突。本機 BreezyVoice Python 3.10.22 環境未安裝 FastAPI／Starlette／Uvicorn，Pydantic 為 2.14.4、Torch／torchaudio 為 2.3.1；現有 Windows MVP 精簡 requirements 不列服務套件。因此未宣稱同一環境可安裝或運行整合服務，Phase C 前須在隔離環境驗證。 |

沒有升級套件，也沒有改動 BreezyVoice 或 Windows 安裝流程。安全公告查詢日期為上述日期；版本查詢結果不等同完整供應鏈掃描。

## Phase B 驗證

| 子階段 | Fake Engine 證據 | 結果 |
|---|---|---|
| B1 | SQLite、原子輸入及 WAV、FIFO、併發提交、單 Worker、所有權隔離、容量與單一實例鎖 | PASS |
| B2 | 取消 202／200／409、完成競態、排隊／執行逾時、保留與 410→404 墓碑、斷線後續作、無部分 WAV | PASS |
| B3 | 重啟 queued 原順序、running／cancel_requested 為 interrupted、done WAV 核對、孤兒／暫存檔清理 | PASS |

測試設定：`max_active=4`（部分測試為 2 或 3）、`max_input_bytes=100`、`max_disk_bytes=1000`、排隊／執行／保留／墓碑各 20 秒；逾時與容量測試覆寫為更小的明確值。這些數值沒有 Windows CPU／CUDA 量測根據，**不得作為產品容量、期限或正式效能門檻**。

內部 `JobStore` 產生擬用 HTTP 狀態碼，Phase B 沒有提供 Job HTTP 端點；410→404 是內部查詢契約的 Fake Engine 測試，尚非 HTTP 驗收。B3 以持久 SQLite 快照模擬行程於 running／cancel_requested 時中斷，未以真實模型或跨主機行程測試替代。

## 實際執行的檢查

- **PASS** `openspec validate service-api-integration --strict`。
- **PASS** `python3 -m unittest tests.test_localtts tests.test_http_contract tests.test_service_api tests.test_job_store tests.test_breezyvoice_p0b3_a3 -v`：28 tests；其中既有核心／Web HTTP／Service API 與文字邊界 22 tests，Phase B 6 tests。
- **PASS** Playwright CLI 以隔離的 Chromium session 開啟 loopback `/docs`，頁面顯示 `/v1/health`；確認固定資產仍能載入。
- **FAIL（測試收集命令）** `python3 -m unittest discover -s tests -v` 在匯入 `test_http_contract`、`test_job_store`、`test_localtts` 時失敗；改用專案既有的 `tests.*` 模組路徑執行同批測例並通過。這是收集路徑問題，不是測例失敗。
- **NOT_RUN** 真實 BreezyVoice 推論、正式容量／效能、Windows CUDA、跨主機 TLS 及 Job HTTP 驗收。
