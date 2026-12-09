# Design

## Context

現有 `ThreadingHTTPServer` 綁定 loopback；`Workflow` 在單一記憶體欄位保存一份狀態與 WAV，背景 daemon thread 生成。`/status` 與 `/download` 沒有 Job ID，UI token 可由首頁取得。`render` 已提供 SRT 逐段進度與全成或全敗 WAV；`LazyEngine` 與 `AutoFallback` 負責既有模型及裝置策略。目前 1 MiB、10 分鐘與單件工作限制未經長篇 Windows 實測定案。詳見現行 API 文件。

## Goals / Non-Goals

**Goals:** 以 FastAPI 自動提供 OpenAPI 與 Swagger UI；保留 SRT／WAV 推論契約與現行 Web UI；提供文字及 SRT 的獨立 Job API；在使用者可寫目錄管理狀態與音訊；以明確設定控制跨主機安全性；限制 GPU 資源與清理容量。

**Non-Goals:** 本變更不改模型、聲線、CUDA／CPU fallback、SRT 對齊演算法或既有推論引擎介面；不引入 Redis、Celery、Docker、雲端服務、系統管理員安裝、SSH Server 或防火牆變更。權利核准與 Windows CUDA 部署驗證仍由既有獨立關卡執行。

## Decisions

1. **FastAPI 傳輸層及版本端點。** 以 FastAPI、Uvicorn 取代標準庫 HTTP server，從路由與模型產生 `/openapi.json`、`/docs`；Swagger UI 的 JS／CSS 資產需隨本機套件提供，不在離線部署時載入 CDN。規劃 `POST /api/v1/jobs/text`（JSON 文字）、`POST /api/v1/jobs/srt`（原始 UTF-8 SRT）、`GET /api/v1/jobs/{id}`、`GET /api/v1/jobs/{id}/audio` 及 `POST /api/v1/jobs/{id}/cancel`。接受回覆為 202，含 ID、狀態與查詢位置；狀態不由 HTTP 連線生命週期決定。路徑屬提案，實作前不是現行 API。使用固定 schema 與契約測試檢查自動產生的規格。
2. **保留現行行為。** `GET /`、`/app.js`、`/style.css`、`/favicon.ico`、`GET /status`、`GET /download`、`POST /jobs` 及本機 UI token 的回覆、Host 檢查、單一 UI 工作槽與瀏覽器流程維持既有測試契約。舊的無 ID 狀態及下載只指向 UI 工作，不得讀到新版 API Job；舊 UI 路徑只允許 loopback peer，跨主機請求即使偽造 Host 也拒絕。舊 UI 與新 API 共用唯一推論 Worker，但資源競爭須有可預期且經測試的回覆。
3. **文字與 SRT 處理。** SRT 沿用 `parse_srt`、`render`、22,050 Hz 單聲道 PCM16 WAV、段落進度及超時失敗契約。文字先檢查 UTF-8、非空、長度與支援的語言範圍，再用既有 `Engine.synthesize` 及既有 PCM 正規化／WAV 封裝路徑輸出完整 WAV；文字沒有 SRT 時間軸或超時段落，成功狀態仍標示實際裝置及 fallback 事件。兩種輸入都不修改模型、參考聲線或推論引擎介面。
4. **本機持久佇列與單一 Worker。** SQLite 以交易保存 Job ID、類型、擁有者、狀態、順序、進度、錯誤與期限；待處理輸入與完成 WAV 存於使用者可寫且限本服務存取的資料目錄，檔名由 Job ID 產生，不使用呼叫端路徑。單一行程持有唯一 Worker／資料目錄鎖，按接受順序取出 queued 工作，序列執行推論；ASGI request 不執行模型。佇列、磁碟與輸入容量有上限，額滿時回 429 或 503 及可辨識錯誤。無 Redis、Celery 或 Docker。服務重啟後 queued 工作可從已保存輸入恢復；執行中的工作標為 interrupted/failed，暫存 WAV 不可下載。
5. **原子完成與生命週期。** 完整 WAV 先寫暫存檔，完成同步與原子改名後才以 SQLite 交易標記 done。取消 queued 工作立即生效；running 工作只在安全段落邊界停止，不中斷 CUDA kernel，文字單次合成可能要等該次呼叫返回。呼叫端斷線不取消已接受工作。定義排隊、執行及結果保留期限；過期狀態回 410，在受控 tombstone 期限後可回 404。啟動時及週期性清理輸入、暫存與過期 WAV，失敗不得提供部分音訊。SRT 上限先維持現值；文字長度、佇列與各期限須由 Windows CUDA／CPU 量測及整合需求定值。
6. **身分及安全連線。** 新版 API 在 loopback 與跨主機模式都使用每個呼叫端獨立的高熵 API key；僅保存雜湊，所有查詢、取消及下載依所有權授權，別人的 Job 回 404。預設綁 `127.0.0.1`。非 loopback 綁定須明確設定且檢查 TLS 憑證／私鑰與 API key 設定，缺項拒絕啟動；Uvicorn 直接提供 TLS，無條件信任的 proxy header 不啟用。跨主機 `/docs` 與 `/openapi.json` 以瀏覽器可用的 HTTP Basic challenge 驗證呼叫端 ID 與同一 API key，Swagger UI 的 API 請求再以 API key security scheme 授權；不得在規格、URL 或日誌內嵌密鑰。Windows 不自動修改防火牆、登錄檔或管理員權限。
7. **Local First 及驗證。** 資料庫、輸入、WAV 與模型均留在本機。模型資產預先準備後，生成不依賴雲端。保留現有 `--device auto` CUDA 優先、僅已辨識不支援算子才重載純 CPU 模型的策略，其他 CUDA 錯誤照原契約失敗；Mac 與 mock 結果不能代替 Windows CUDA 實測。Windows CUDA 部署驗證可獨立進行，不以本提案實作為前提。

## Risks / Trade-offs

- [長篇 SRT 耗時與音訊記憶體／磁碟成長] → 先保留保守上限，測量 Windows 資源後核准提高；設定佇列、磁碟配額與清理。
- [服務重啟造成工作中斷] → 明確標為中斷失敗，可查詢原因；只在完整 WAV 原子寫入後標示成功。
- [跨主機私鑰與憑證管理複雜] → 啟用前檢查檔案權限／路徑與 TLS；部署文件說明憑證輪替，預設不開放網路。
- [舊 UI 與新 API 共用資源時互相影響或資料外洩] → 舊路徑只讀 UI 工作且限制 loopback peer；加入跨端併發與授權回歸測試。
- [FastAPI／Uvicorn 造成舊 HTTP 行為變動] → 以現行 HTTP 與瀏覽器測試固定狀態碼、body、header 及 UI 流程，再切換傳輸層。
- [SQLite 與本機檔案失同步或多實例爭用] → 單一行程鎖、交易及原子檔案發布；重啟時核對狀態與清理孤兒檔案。

## Migration Plan

1. 先以測試固定現行 loopback UI、錯誤、fallback 與 WAV 行為；記錄目前手工 OpenAPI 只描述舊路徑。
2. 加入本機 Job 管理層、SQLite／檔案儲存、單一 Worker、文字與 SRT 版本端點，再以 FastAPI 承接舊路徑；從路由產生 OpenAPI，驗證重啟、清理及契約相容性。
3. 在認證、TLS、權利與安全驗收完成後才提供可選的跨主機啟動方式。保留舊 UI loopback 路徑；回復舊版本須有資料庫備份／版本相容及已接受工作處置程序，不能直接把新 Job 資料當成舊版可讀。

## Open Questions

- 實際長篇 SRT 上限、文字長度、佇列／磁碟容量、保留期限與工作期限須由 Windows 實測與整合需求定值，並記錄預設值及設定上限後才能實作放寬。
