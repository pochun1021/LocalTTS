# LocalTTS

目前 MVP 開發及驗收順序見 [開發計畫](docs/mvp-development-plan.md)。Functional、Performance、Security 分別判定；既有 C-P0 安全 FAIL 仍有效，受控地端開發可繼續，正式安全驗收前不得公開部署。

LocalTTS 依 UTF-8 SRT 時間軸，使用本機 BreezyVoice 產生繁體中文配音 WAV。預設採 **GPU First、CPU Fallback**：偵測到 CUDA 時選用 CUDA；未偵測到相容 GPU 時明示原因並使用 CPU。已知 MPS 原生 HiFT 算子失敗，暫不自動使用 MPS 或 Hybrid MPS。辨識到不支援的 CUDA 算子時，保留原始錯誤並以新的 CPU 模型重試；其他 CUDA 錯誤會停止，不會靜默切換裝置。

**目前使用的 TTS 模型：** [MediaTek-Research/BreezyVoice](https://huggingface.co/MediaTek-Research/BreezyVoice) 技術候選，固定模型 revision `e33b502e0ac21c16b0ee0d00df66ac3fa737393d`；使用 [BreezyVoice 上游程式](https://github.com/mtkresearch/BreezyVoice)及其 `data/example.wav` 作為參考音訊。這不是已核准的預設模型或聲線；權利與品質限制見[模型與聲線權利](docs/model-rights.md)。

定位為地端 TTS Service；Web UI 是本機使用端。FastAPI 已承接舊 UI 路徑，與具獨立 API key、Job ID、持久化及單一 Worker 的 v1 Service API 共用推論資源。預設仍只監聽 `127.0.0.1`；跨主機模式須明確啟用 TLS 與認證，尚未完成實際跨主機及 Windows 驗收。詳見 [整合指南](docs/api-integration.md)、[舊 UI API Reference](docs/api-reference.md)、[舊路徑 OpenAPI 描述](docs/openapi.yaml)及[架構與設定](docs/service-architecture.md)。v1 OpenAPI 由執行中的 FastAPI `/openapi.json` 自動產生。

| 能力 | 狀態 | 證據／界線 |
| --- | --- | --- |
| 同機 SRT 提交、狀態查詢與 WAV 下載 | **已實作；Mac Web UI 遷移回歸 PASS** | [Mac MVP 紀錄](docs/evaluations/mac-mvp.md)及[Phase D／E Mac 整合](docs/evaluations/phase-de-mac-integration-20261209.md) |
| Windows CUDA、離線與 Web UI 全流程 | **NOT_RUN／PARTIAL** | 見 [Windows 指南](docs/windows-deployment.md)與既有評估，不能用 Mac 結果替代 |
| 多 Job ID、持久化與主動清理 | **Phase B 內部 Job 管理及 C0–C2 loopback API 已實作；Mac HTTP 驗收 PASS** | [分離驗收紀錄](docs/evaluations/service-api-mvp-gates-20261209.md)、[API 使用方式](docs/api-integration.md)與[OpenSpec](openspec/changes/service-api-integration/proposal.md) |
| 跨主機 API | **Mac TLS loopback 程式驗證；跨主機 NOT_RUN** | 需明確啟用與 TLS；正式安全、權利及平台驗收未完成，禁止公開部署 |

OpenAPI 是 HTTP API 文件格式，OpenSpec 是本專案的變更規格流程；兩者都不需要 OpenAI 服務或雲端推論。

使用者環境安裝 `requirements-service.txt` 後，`python -m localtts.service_api --port 8766` 提供健康與文件路由；加入私有資料目錄、呼叫端憑證、容量設定及候選模型旗標後開啟 Job API 與同機 UI。`scripts/localtts.py serve --experimental-candidate` 只啟動單槽 UI。詳見 [API 整合指南](docs/api-integration.md)；兩個入口不可使用同一埠。Phase A、B 與 B-R1 的驗證界線分別見[Phase A 紀錄](docs/evaluations/service-api-phase-a.md)、[Phase B 紀錄](docs/evaluations/service-api-phase-b.md)與[B-R1 審查證據](docs/evaluations/service-api-b-r1.md)。

目前模型與參考聲線仍屬待人工聽測、授權及 Windows 實機確認的候選。程式可供驗證與部署準備；未實測的 Windows CUDA、完整離線能力與台灣華語品質不可標示為通過。使用限制與待核准事項見[模型與聲線權利](docs/model-rights.md)。既有 [MPS FAIL 證據](docs/evaluations/breezyvoice-p0b3-b2-b.md)保留。

## Windows RTX 5080 Laptop

依 [Windows 部署與驗證](docs/windows-deployment.md)安裝獨立 Python 3.10 模型環境與 Service API overlay、準備固定版本模型，執行 CUDA／`auto`／CPU 的單句、16 句、SRT 及真實 HTTP 測試，再啟動本機 Web UI 進行瀏覽器與音訊驗收。此流程會輸出裝置、RTF、耗時、VRAM、RAM、WAV 與字幕起點偏差證據；部署前所有 Windows 專屬結果維持 NOT_RUN。

### 本機 Web UI 快速使用

在一般使用者 PowerShell 中、於專案根目錄執行一次 [Windows 部署步驟](docs/windows-deployment.md#部署及連續測試)。完成後，每次要使用時執行：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows_webui.ps1
```

在同一台電腦開啟 `http://127.0.0.1:8765/`，選擇 UTF-8 `.srt` 字幕檔，按「開始生成」；顯示完成後按「下載完整 WAV」。一次只處理一件工作；完成或失敗時依頁面顯示的狀態與問題處理。結束使用時在啟動服務的 PowerShell 視窗按 Ctrl+C。字幕格式、限制及操作細節見 [Windows Web UI 使用方式](docs/windows-deployment.md#使用本機-web-ui)；需要程式呼叫的使用者見 [API 指南](docs/api-integration.md)。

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
