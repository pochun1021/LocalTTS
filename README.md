# LocalTTS

目前 MVP 開發及驗收順序見 [開發計畫](docs/mvp-development-plan.md)。Functional、Performance、Security 分別判定；既有 C-P0 安全 FAIL 仍有效，受控地端開發可繼續，正式安全驗收前不得公開部署。

LocalTTS 依 UTF-8 SRT 時間軸，使用本機 BreezyVoice 產生繁體中文配音 WAV。預設採 **GPU First、CPU Fallback**：偵測到 CUDA 時選用 CUDA；未偵測到相容 GPU 時明示原因並使用 CPU。已知 MPS 原生 HiFT 算子失敗，暫不自動使用 MPS 或 Hybrid MPS。辨識到不支援的 CUDA 算子時，保留原始錯誤並以新的 CPU 模型重試；其他 CUDA 錯誤會停止，不會靜默切換裝置。

定位為地端 TTS Service；Web UI 是目前的一個本機使用端。現有 HTTP 端點可供**同一主機**上的程式整合，但服務只監聽 `127.0.0.1`，一次只處理一件工作，沒有跨主機 API 認證、Job ID 或持久化。詳見 [整合指南](docs/api-integration.md)、[API Reference](docs/api-reference.md)、[OpenAPI 描述](docs/openapi.yaml)及[架構與設定](docs/service-architecture.md)。OpenAPI 是依現有 `http.server` 路由手工核對的描述，程式目前不會自動產生規格或 `/openapi.json`。

| 能力 | 狀態 | 證據／界線 |
| --- | --- | --- |
| 同機 SRT 提交、狀態查詢與 WAV 下載 | **已實作；Mac Web UI 流程已驗證** | [Mac MVP 紀錄](docs/evaluations/mac-mvp.md)；獨立 API 客戶端與多呼叫端整合尚未驗證，且目前只有一個全域工作 |
| Windows CUDA、離線與 Web UI 全流程 | **NOT_RUN／PARTIAL** | 見 [Windows 指南](docs/windows-deployment.md)與既有評估，不能用 Mac 結果替代 |
| 多 Job ID、持久化與主動清理 | **Phase B 內部 Job 管理及 C0–C2 loopback API 已實作；Mac HTTP 驗收 PASS** | [分離驗收紀錄](docs/evaluations/service-api-mvp-gates-20261209.md)、[API 使用方式](docs/api-integration.md)與[OpenSpec](openspec/changes/service-api-integration/proposal.md) |
| 跨主機 API | **NOT_RUN／未啟用** | 正式安全、TLS、權利及平台驗收未完成，禁止公開部署 |

OpenAPI 是 HTTP API 文件格式，OpenSpec 是本專案的變更規格流程；兩者都不需要 OpenAI 服務或雲端推論。

`service-api-integration` Phase A 有獨立 API 基礎入口：在使用者自己的 Python 環境安裝 `requirements-service.txt` 後，執行 `python -m localtts.service_api --port 8765`，可在同機查看 `/v1/health`、`/openapi.json` 與 `/docs`。Phase C Job 路由需額外明確提供私有資料目錄、呼叫端憑證、容量設定及候選模型旗標，見 [API 整合指南](docs/api-integration.md)；同一埠不能同時執行既有 `serve`。Phase A、B 與 B-R1 的驗證界線分別見[Phase A 紀錄](docs/evaluations/service-api-phase-a.md)、[Phase B 紀錄](docs/evaluations/service-api-phase-b.md)與[B-R1 審查證據](docs/evaluations/service-api-b-r1.md)。

目前模型與參考聲線仍屬待人工聽測、授權及 Windows 實機確認的候選。程式可供驗證與部署準備；未實測的 Windows CUDA、完整離線能力與台灣華語品質不可標示為通過。使用限制與待核准事項見[模型與聲線權利](docs/model-rights.md)。既有 [MPS FAIL 證據](docs/evaluations/breezyvoice-p0b3-b2-b.md)保留。

## Windows RTX 5080 Laptop

依 [Windows 部署與驗證](docs/windows-deployment.md)安裝獨立 Python 3.10 環境、準備固定版本模型，依序執行單句 smoke、16 句 benchmark、完整 SRT 測試，再啟動僅監聽 `127.0.0.1` 的 Web UI。此流程會輸出裝置、RTF、耗時、VRAM、RAM、WAV 與字幕起點偏差證據。

## 核心行為

- SRT 支援 UTF-8／UTF-8 BOM、多行文字及毫秒時間；倒序、重疊、空文字或無效時間在推論前拒絕。
- 常見數字做保守正規化；`Wi-Fi`、`USB-C`、`GPT-4` 受保護。未涵蓋的數值語法不宣稱完成語言學正規化，實際模型輸入記於證據中。
- 音訊統一為 22050 Hz、單聲道 PCM16；測得模型片段前導靜音後保留 50 毫秒前緣並依影格放入時間軸，保留字幕間與尾端靜音。多段超時或推論錯誤會彙整且不交付部分 WAV。
- 語速調整預設關閉，因尚無經人工核准的可接受倍率。
- Web 預設限制 1 MiB SRT、10 分鐘時間軸、一次一件工作，完成結果保留一小時。限制屬保守暫定值，需依 Windows 實測再檢視。

## 本機程式測試

```sh
python3 -m unittest tests.test_localtts -v
openspec validate local-tts-mvp --strict
```

模型權重與依賴環境位於 Git 忽略的 `models/`；執行時輸出位於 Git 忽略的 `outputs/`。經核對的評估 JSON／WAV 另存於 `docs/evaluations/`。OpenSpec 任務狀態見 [tasks.md](openspec/changes/local-tts-mvp/tasks.md)。

Mac CPU 的單句、16 句、SRT 與本機 Web 實測數據、原始 WAV 及未驗證項目見 [評估紀錄](docs/evaluations/mac-mvp.md)。
