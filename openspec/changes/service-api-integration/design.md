# Design

## Context

現有 `ThreadingHTTPServer` 綁定 loopback；`Workflow` 在單一記憶體欄位保存一份狀態與 WAV，背景 daemon thread 生成。`/status` 與 `/download` 沒有 Job ID，UI token 可由首頁取得。`render` 已提供 SRT 逐段進度與全成或全敗 WAV；`LazyEngine` 與 `AutoFallback` 負責既有模型及裝置策略。目前 1 MiB、10 分鐘與單件工作限制未經長篇 Windows 實測定案。詳見現行 API 文件。

## Goals / Non-Goals

**Goals:** 以 FastAPI 自動提供 OpenAPI 與 Swagger UI；保留 SRT／WAV 推論契約與現行 Web UI；提供文字及 SRT 的獨立 Job API；在使用者可寫目錄管理狀態與音訊；以明確設定控制跨主機安全性；限制 GPU 資源與清理容量。

**Non-Goals:** 本變更不改模型、聲線、CUDA／CPU fallback、SRT 對齊演算法或既有推論引擎介面；不引入 Redis、Celery、Docker、雲端服務、系統管理員安裝、SSH Server 或防火牆變更。權利核准與 Windows CUDA 部署驗證仍由既有獨立關卡執行。

## Decisions

1. **FastAPI 傳輸層及版本端點。** 以 FastAPI、Uvicorn 建立 Service API，再於 Phase D 承接舊 Web UI；從路由與模型產生 `/openapi.json`、`/docs`，Swagger UI 的 JS／CSS 資產隨本機套件提供。所有新業務端點使用 `/v1`，第一版規劃 `POST /v1/jobs/text`（JSON 文字）、`POST /v1/jobs/srt`（原始 UTF-8 SRT）、`GET /v1/jobs/{id}`、`GET /v1/jobs/{id}/audio` 及 `POST /v1/jobs/{id}/cancel`；不提供 `/api/v1` 或無版本別名。`/v1/health` 只回報 API 行程健康與版本，不宣稱模型、CUDA 或 Job Worker 已可用。未知版本回 404 並附可辨識的版本錯誤，不自動映射到 v1。接受 Job 回覆為 202，含 ID、狀態與查詢位置。路徑屬提案，實作前不是現行 API；每階段 OpenAPI 只公布已實作的路由。
2. **保留現行行為。** `GET /`、`/app.js`、`/style.css`、`/favicon.ico`、`GET /status`、`GET /download`、`POST /jobs` 及本機 UI token 的回覆、Host 檢查、單一 UI 工作槽與瀏覽器流程維持既有測試契約。舊的無 ID 狀態及下載只指向 UI 工作，不得讀到新版 API Job；舊 UI 路徑只允許 loopback peer，跨主機請求即使偽造 Host 也拒絕。舊 UI 與新 API 共用唯一推論 Worker，但資源競爭須有可預期且經測試的回覆。
3. **文字與 SRT 處理。** SRT 沿用 `parse_srt`、`render`、22,050 Hz 單聲道 PCM16 WAV、段落進度及超時失敗契約。文字先檢查 UTF-8、非空、長度與支援的語言範圍，再用既有 `Engine.synthesize` 及既有 PCM 正規化／WAV 封裝路徑輸出完整 WAV；文字沒有 SRT 時間軸或超時段落，成功狀態仍標示實際裝置及 fallback 事件。兩種輸入都不修改模型、參考聲線或推論引擎介面。
4. **本機持久佇列與單一 Worker。** SQLite 以交易保存 Job ID、類型、擁有者、狀態、順序、進度、錯誤與期限；待處理輸入與完成 WAV 存於使用者可寫且限本服務存取的資料目錄，檔名由 Job ID 產生。單一行程持有唯一 Worker／資料目錄鎖，按接受順序取出 queued 工作，序列執行推論；ASGI request 不執行模型。佇列、磁碟與輸入容量有上限，額滿回 429 及可辨識錯誤，儲存不可用回 503；兩者不得建立半成品 Job。無 Redis、Celery 或 Docker。接受提交前須先將輸入完整落盤並以交易建立 queued 記錄；重啟後 queued 工作依原順序恢復，running／cancel_requested 轉 failed 並標記 `interrupted`，完整 done 且 WAV 核對成功者維持可下載。損毀或缺失的檔案不得保留 done，孤兒／暫存檔在啟動時清理；多實例啟動應被拒絕。
5. **原子完成與生命週期。** 公開狀態為 queued → running → done／failed／cancelled，取消執行中工作時先轉 cancel_requested，僅能再轉 cancelled 或 failed；terminal 狀態不得回到 queued 或 running。完整 WAV 先寫同一目錄暫存檔，完成同步與原子改名後才以 SQLite 交易標記 done。queued 取消立即轉 cancelled；running 取消回 202 並在安全段落邊界停止，不中斷 CUDA kernel；文字單次合成要等該次呼叫返回。已 done／failed／expired 的取消回 409；重複取消 cancelled 回 200。取消請求一旦接受，不得再標 done；完成與取消競態須以交易決定唯一結果。呼叫端斷線不取消已接受工作。排隊與執行期限分別導致 failed，錯誤碼區分 `queue_timeout`、`execution_timeout`；超時亦只在安全邊界處理。terminal 保留期限後轉 expired 並刪除輸入及 WAV，狀態／下載在 tombstone 期間回 410，tombstone 清除後回 404；啟動時及週期性清理，失敗不得提供部分音訊。實際期限、文字長度、佇列與磁碟數值須由 Windows CUDA／CPU 量測及整合需求核准，未核准前不提高既有 SRT 上限。
6. **身分及安全連線。** Phase C 開放任何 Job HTTP 路由前，本機新版 API 即使用每個呼叫端獨立的高熵 API key；僅保存雜湊，所有提交、查詢、取消及下載依所有權授權，別人的 Job 回 404。Phase B 的內部 Job 管理器不開放 HTTP Job 路由。跨主機模式沿用此認證。預設綁 `127.0.0.1`。非 loopback 綁定須明確設定且檢查 TLS 憑證／私鑰與 API key 設定，缺項拒絕啟動；Uvicorn 直接提供 TLS，無條件信任的 proxy header 不啟用。跨主機 `/docs` 與 `/openapi.json` 以瀏覽器可用的 HTTP Basic challenge 驗證呼叫端 ID 與同一 API key，Swagger UI 的 API 請求再以 API key security scheme 授權；不得在規格、URL 或日誌內嵌密鑰。Windows 不自動修改防火牆、登錄檔或管理員權限。
7. **Local First 及驗證。** 資料庫、輸入、WAV 與模型均留在本機。模型資產預先準備後，生成不依賴雲端。保留現有 `--device auto` CUDA 優先、僅已辨識不支援算子才重載純 CPU 模型的策略，其他 CUDA 錯誤照原契約失敗；Mac 與 mock 結果不能代替 Windows CUDA 實測。Windows CUDA 部署驗證可獨立進行，不以本提案實作為前提。

8. **可觀測性與隔離。** 每個 Job 狀態有型別、建立／更新時間、公開狀態、進度、錯誤碼、`requested_device`、`actual_device`、`components` 及 `device_events`；尚未載入模型時 `actual_device` 為 null，不能推論為 CUDA 成功。Fallback 事件保留原始 CUDA 失敗類型、判定為受支援回退的原因與新 CPU 模型的實際執行裝置；對外僅提供不含本機路徑與堆疊的摘要，受控診斷保留完整證據。Job 的所有權在建立時固定，所有查詢、取消、下載先認證再查所有權，其他呼叫端一律取得 404。FIFO 序列推論不使狀態、WAV 或裝置事件跨 Job 混用。

9. **獨立 HTTP Client 驗收。** 以獨立於 Web UI 的 HTTP Client 行程，經真正 loopback HTTP 呼叫提交文字及 SRT、輪詢各自 ID、下載並解碼完整 WAV，並覆蓋錯誤、取消、重啟與多呼叫端隔離。fixture／假引擎測試與真實模型驗收分開報告；不得以 app 內部呼叫、Swagger UI 或 mock 成功代替獨立整合證據。跨主機模式另驗證 TLS 與權限；Windows CUDA 部署結果是獨立證據，不是 API 功能已通過的替代品。

10. **Phase B-R1 修正。** 以獨立維護執行緒週期檢查 queued 期限與 terminal 清理；推論仍由唯一 Worker 序列執行。維護及儲存異常須留下受控診斷並反映於內部健康狀態，不得無聲結束執行緒。提交及原子完成時保存輸入與 WAV 的大小及 SHA-256；重啟恢復 queued、核對 done 及每次下載都重新驗證檔案完整性，異常工作不得執行或交付音訊。Phase B 不新增 Job HTTP 路由，內部健康資訊亦不作為 Phase A `/v1/health` 的 Worker 驗收聲明。依賴相容性在隔離 venv 驗證；現有模型環境與 Windows CUDA 部署維持獨立。

## Risks / Trade-offs

- [長篇 SRT 耗時與音訊記憶體／磁碟成長] → 先保留保守上限，測量 Windows 資源後核准提高；設定佇列、磁碟配額與清理。
- [服務重啟造成工作中斷] → 明確標為中斷失敗，可查詢原因；只在完整 WAV 原子寫入後標示成功。
- [跨主機私鑰與憑證管理複雜] → 啟用前檢查檔案權限／路徑與 TLS；部署文件說明憑證輪替，預設不開放網路。
- [舊 UI 與新 API 共用資源時互相影響或資料外洩] → 舊路徑只讀 UI 工作且限制 loopback peer；加入跨端併發與授權回歸測試。
- [FastAPI／Uvicorn 造成舊 HTTP 行為變動] → 以現行 HTTP 與瀏覽器測試固定狀態碼、body、header 及 UI 流程，再切換傳輸層。
- [SQLite 與本機檔案失同步或多實例爭用] → 單一行程鎖、交易及原子檔案發布；重啟時核對狀態與清理孤兒檔案。

## Migration Plan

**2026-12-09 驗收順序調整。** C-P0 原安全關卡結果維持 FAIL，C-P0、R1、R2 與 R3 嘗試的原始紀錄和鎖定檔全數保留。R3 依賴升級與漏洞修補暫停；先以現有可運作模型環境完成 Mac 上 Phase D／E 可驗證功能、固定樣本、HTTP 與 Web UI 整合回歸，整合 Windows 部署候選，再統一至 RTX 5080 Laptop 測 CUDA／CPU 與 GPU First／Fallback。實際跨主機連線仍需獨立主機證據。Functional Gate 判定輸出與 HTTP 行為，Performance Gate 判定實測資源與時間，Security Gate 獨立維持 FAIL，直到 MVP 功能完成後的 Security Hardening 修補及完整回歸。Security FAIL 不阻斷受控地端開發，但任何可直接利用的重大漏洞須即時優先處理，正式安全驗收及權利核准前不得公開部署。三種 Gate 各自記錄 PASS／FAIL／PARTIAL／NOT_RUN，不相互代判。

1. **Phase A API 基礎：** 固定現行 HTTP／推論回歸基線；新增獨立 FastAPI app、loopback 啟動入口、`/v1/health`、自動 OpenAPI 與離線 Swagger UI、版本錯誤及基礎 HTTP 測試。現有 `serve`、Web UI、Job 與推論路徑仍照舊；不發布未實作的 Job 路由。此階段不宣稱服務整合、效能或 CUDA 通過。
2. **Phase B Job 管理：** SQLite、輸入／結果檔案、單一 Worker、生命週期、取消／期限／清理、重啟恢復與所有權；以假引擎測試狀態及並發，不接模型。
3. **Phase C 本機認證與推論整合：** 先加入每呼叫端 API key 與所有權授權，再開放 Job HTTP 路由；將文字及 SRT Job 接到既有引擎與 WAV 契約，補全實際裝置／Fallback 事件及版本 API 的生成端點；驗證 CPU／CUDA 證據分級。
4. **Phase D Web UI 遷移：** FastAPI 承接舊路徑，保留 loopback UI token、單一 UI 工作槽及原 HTTP／瀏覽器契約；與 API Job 共用 Worker 並測試隔離。
5. **Phase E 跨主機安全與整合驗證：** 沿用 Phase C 的 API key，加入明確啟用、TLS、遠端 docs 保護與 Windows 非管理員部署；先在 Mac 測 TLS 與獨立 HTTP Client，實際跨主機及 Windows 端驗收在部署候選形成後進行。模型／聲線權利核准前不宣稱正式對外可用。回復舊版本須有資料庫備份／已接受工作處置程序。

## Open Questions

- 實際長篇 SRT 上限、文字長度、佇列／磁碟容量、保留期限與工作期限須由 Windows 實測與整合需求定值，並記錄預設值及設定上限後才能實作放寬。
