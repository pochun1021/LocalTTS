# Phase D／E Mac 整合紀錄（2026-12-09）

本輪沿用 `feature/service-api-integration`、既有模型資產與隔離的 Python 3.12 組合環境；未升級模型依賴、重做漏洞盤點或修改舊基線。D1／D2 的舊 UI 路由已遷至 FastAPI，並和 v1 Job API 共用 JobStore 唯一 Worker。E1 的明確遠端啟用、TLS 與文件認證在 Mac loopback 測試；實際跨主機與 Windows 專屬結果另列待驗。

| 項目 | 狀態 | 證據與界線 |
| --- | --- | --- |
| 完整 Python 功能回歸 | **PASS** | `python3 -m unittest discover -s tests -q`：41 tests OK。包含原 HTTP 契約、Job Store、API、UI／API 容量與隔離、UI 重啟、TLS 文件認證及偽造 Host 拒絕。 |
| 真實模型獨立 HTTP Client | **PASS（Mac CPU）** | [JSON](localtts-phase-de-real-http-20261209.json)：文字及四段 SRT 都 `done`、`actual_device=cpu`；下載 WAV 均為 22,050 Hz、單聲道 PCM16。文字 127,488 影格、SHA256 `1d5f9f2c101fbf72ab79c876dfc48893cd6978f7be3ca107ef80f2b365ed932f`；SRT 4/4、超時 0、1,543,500 影格、SHA256 `811097b1d5e9701a2f1194bf96e6de210dd3e314b8c7e755f78283871ee46b37`。[文字 WAV](localtts-phase-de-real-http-20261209-text.wav)、[SRT WAV](localtts-phase-de-real-http-20261209-srt.wav)。獨立 HTTP Client 以真實模型執行；取消、重啟及多呼叫端隔離由假引擎獨立 HTTP 測試覆蓋。 |
| 遷移後 Web UI 真實模型 | **PASS（Mac CPU／Chromium）** | Playwright CLI 上傳四段 SRT，觀察 0/4 至 4/4 的進度、超時 0 與完成下載。[進度畫面](phase-de-mac-ui-progress.png)、[完成畫面](phase-de-mac-ui-complete.png)、[下載 WAV](phase-de-mac-ui.wav)。WAV 22,050 Hz、單聲道 PCM16、70 秒、SHA256 `6a58aa16350d077c9c70344210ee006b6f5e6489cba3ae397bad2e58d7f770ef`，與既有 Mac UI 基線相同。未進行人工抽聽，也未以 Chromium 宣稱 Safari 相容。 |
| TLS／認證 | **PASS（Mac loopback 程式驗證）** | 暫存自簽 TLS 憑證，以驗證憑證的 HTTPS Client 測文件 Basic challenge、Swagger 資產與 Bearer Job；無憑證／未明確啟用時拒絕啟動，偽造本機 Host 且非 loopback peer 的舊 UI 請求回 403。這不是兩台主機的網路驗收。 |
| Windows RTX 5080 Laptop | **NOT_RUN／BLOCKED** | 已備妥非管理員安裝、Service API overlay、環境檢查、CUDA／`auto`／CPU、真實 HTTP、Web UI 啟動及證據回收腳本；目前沒有 Windows 主機執行結果。PowerShell 腳本也未在本機解析或執行。 |
| Performance／Security | **PARTIAL／FAIL** | Mac CPU 固定 16 句與 SRT 效能沿用[分離驗收紀錄](service-api-mvp-gates-20261209.md)，本輪未重跑未改動的固定推論基線；Windows 指標與正式門檻待驗。Security 維持 C-P0／R2 的 FAIL，Hardening 暫停。 |

尚待 Windows 實機與人工驗收：原生 CUDA、`auto` GPU First／實際受控 CPU Fallback、強制 CPU 的 16 句與 SRT RTF／RAM／VRAM、真實 HTTP 與瀏覽器下載／抽聽、實際斷網、權利與音質核准、容量及效能門檻，以及跨主機 TLS。未實際觸發 fallback 時該項仍為 NOT_RUN；強制 CPU 不代替 fallback。
