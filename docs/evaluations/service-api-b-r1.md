# Service API Phase B-R1 審查證據

日期：2026-12-09。此輪修正 Phase B Conditional NO-GO；仍僅用 Fake Engine，不提供 Job HTTP 路由，不接真實模型，不改既有 Web UI 或 Windows CUDA 部署。

## 排程、異常與資料完整性

- 維護執行緒獨立於唯一推論 Worker，週期檢查 queued 期限與 terminal 清理。測試在 Fake Engine 刻意阻塞時，確認排隊工作已失敗且舊結果已進入 tombstone，Worker 仍處於 running。
- 清理檔案刪除失敗及 Worker 讀取失敗均由受控日誌與內部 `JobStore.health()` 留下元件、異常型別、時間與累計次數；測試確認執行緒存活、清理可重試且後續 Job 可執行。Phase A `/v1/health` 仍只代表 API 行程存活，不宣稱 Job Worker 或模型健康。
- SQLite 保存輸入與 WAV 的位元組數及 SHA-256。重啟時核對 queued 輸入及 done WAV；下載前再驗證 WAV 格式、大小及雜湊。同長度竄改會降為 failed，不能繼續推論或交付音訊。
- 真實子行程測試在 Worker 執行中強制終止該行程，另一行程同時使用資料目錄被鎖拒絕；重啟後原 running 工作為 `interrupted`，queued 工作續跑。
- FIFO 併發測試改以 SQLite `seq` 斷言實際接受順序。`unittest discover` 匯入問題是 BreezyVoice 測試把 `scripts/` 長期置於 `sys.path` 最前，導致 `scripts/localtts.py` 遮蔽套件；測試已於匯入後還原路徑。

測試仍以明確注入的短期限與小容量驗證狀態，不代表正式容量、期限或效能驗收。既有 [Phase B 證據](service-api-phase-b.md)與失敗紀錄保留。

## 安全相容性隔離驗證

- 既有 BreezyVoice venv：Python 3.10.22、Torch／torchaudio 2.3.1、Pydantic 2.14.4、onnxruntime 1.22.1；沒有 FastAPI／Starlette／Uvicorn。上游完整 requirements 固定 `fastapi==0.111.0`、`pydantic==2.7.0`，與安全候選不同。現有模型環境未修改。
- Python 3.10 隔離 venv 安裝 FastAPI 0.163.2 **FAIL**：此版本要求 Python ≥3.11。改用現有 Python 3.12.13 建立全新 `/private/tmp` venv。
- Python 3.12 候選：FastAPI 0.163.2、Starlette 1.3.1、Pydantic 2.14.4、Uvicorn 0.27.0.post1。[服務套件 `pip freeze --all` 鎖定](service-api-b-r1-py312.lock)與[加入推論依賴後的完整鎖定](service-api-b-r1-combined-py312.lock)均已保存；組合環境 `pip check` exit 0，原有 Service API HTTP 測試 1 test PASS。GitHub Advisory Database 對上述 FastAPI／Starlette／Pydantic／Uvicorn 精確版本查詢沒有回傳未撤回的直接公告；此查詢不等於完整供應鏈稽核。[FastAPI 安全公告](https://github.com/fastapi/fastapi/security/advisories/GHSA-f56c-v883-vx8r)指出修補版 0.163.2。
- 安全候選 FastAPI 0.163.2 要求 Pydantic ≥2.9.0；與 BreezyVoice 上游固定的 2.7.0 一起執行 `pip install --dry-run`，resolver **FAIL**（`ResolutionImpossible`）。隔離覆寫測試經使用者授權，不修改上游檔案或既有模型環境。
- 現有 Windows 推論精簡清單固定 onnxruntime 1.16.3，在 Python 3.12 無可用 wheel；隔離測試改用現有 Mac BreezyVoice 環境已使用的 1.22.1。此結果不能替代 Windows CUDA 部署驗證。
- 推論依賴第一次解析於舊套件建置階段因 `pkg_resources` 缺席失敗；只在隔離 venv 安裝 `setuptools==80.9.0`、`wheel`，並以 `--no-build-isolation` 重新解析及安裝後成功。直接匯入上游 `single_inference` 因 `ttsfrd`／`tn` 缺席失敗；改循本專案現有 BreezyVoice adapter 使用的 `install_identity_normalizer()` 匯入路徑，`single_inference.CustomCosyVoice` 與服務套件可在同一 Python 3.12 行程匯入。此 shim 只供該路徑的匯入及既有模型流程使用，不代表官方 TN 正規化或真實推論已驗收。
- **PASS（限定範圍）** 隔離 Python 3.12 的服務／推論套件可共存、`pip check` 通過、BreezyVoice 推論原始碼按既有 adapter 路徑匯入、Service API HTTP smoke 通過。未覆寫的 BreezyVoice 上游完整 requirements 仍解析衝突，候選組合不是其原始版本鎖定；真實模型、Windows CUDA 及完整供應鏈安全稽核均未執行。

## 回歸與界線

- **PASS** `python3 -m unittest discover -s tests -v`：34 tests，包含既有 22 項與 Phase B／B-R1 12 項；`unittest discover` 已可直接收集全部測例。
- **PASS** `openspec validate service-api-integration --strict`；`python3 -m compileall -q` 與 `git diff --check`。
- **PASS（隔離環境）** Python 3.12 組合 `pip check` exit 0、服務 HTTP smoke 1 test、BreezyVoice 推論原始碼按既有 shim 匯入。
- **NOT_RUN** 真實 BreezyVoice 推論、正式效能／容量、Windows CUDA、跨主機 TLS 與 Phase C Job HTTP 驗收。
