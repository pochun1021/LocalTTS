# Service API Phase A 驗證紀錄

日期：2026-12-09。範圍：獨立 FastAPI 入口、`/v1` 版本邊界、健康檢查、OpenAPI、離線 Swagger UI；現行 `serve`、Web UI 與推論程式保持原狀。

| 檢查 | 狀態 | 證據 |
| --- | --- | --- |
| 既有核心／Workflow／裝置回歸 | **PASS** | `python3 -m unittest tests/test_localtts.py`：18 tests passed |
| 既有 loopback HTTP 契約 | **PASS** | `python3 -m unittest discover -s tests -p test_http_contract.py`：1 test passed；涵蓋 UI、token、Host、POST、狀態與 WAV |
| 獨立 HTTP Client 對 Phase A 服務 | **PASS** | `python3 -m unittest discover -s tests -p test_service_api.py`：1 test passed；API 由另一行程啟動，驗證 `/v1/health`、未知版本 404、OpenAPI 僅含健康路由及本機文件資產 |
| Chromium 中的 Swagger UI | **PASS** | Playwright CLI 開啟 `http://127.0.0.1:18765/docs`，可見 `GET /v1/health`；JS、CSS、favicon、OpenAPI 均從該 localhost 取得 200；console 無錯誤 |
| 真實模型、Job、效能／容量、Windows CUDA | **NOT_RUN** | Phase A 尚無 Job 路由及 Worker；Windows CUDA 部署驗證依原計畫獨立進行 |

Swagger UI 靜態資產固定為 `swagger-ui-dist@5.9.0`，來源與授權見 `localtts/static/swagger-ui/README.md`。目前用 `python -m localtts.service_api --port <明確指定的本機埠>` 啟動，固定監聽 `127.0.0.1`。現行 `scripts/localtts.py serve` 不會改用此入口。驗證使用暫時測試埠與假音訊；結果不代表實際語音品質或 Windows 非管理員實機部署通過。
