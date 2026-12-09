# LocalTTS MVP 分離驗收紀錄（2026-12-09）

本次沿用 `models/breezyvoice-p0b2/.venv` Python 3.10 與既有本機模型資產，`HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1`；沒有升級或覆寫模型環境與依賴鎖定。原 [C-P0 FAIL](service-api-c-p0.md)、[R2 裁剪與安全稽核](service-api-c-p0-r2.md)、Phase B-R1、所有 R3 嘗試檔及既有 [Mac CPU 基線](mac-mvp.md)保留。原始執行 JSON 中 `/private/tmp` 是執行時輸出路徑；WAV 複本另存於本目錄。

| Gate／項目 | 結果 | 實測與界線 |
| --- | --- | --- |
| Functional：Mac CPU 固定 16 句 | **PASS** | [原始 JSON](service-api-functional-16-20261209.json) 16/16；16 份 [WAV](service-api-functional-16-audio/) 與既有 `mac-mvp-benchmark-final.json` 的影格及 SHA-256 皆 16/16 相同。 |
| Functional：Mac CPU 四段 SRT | **PASS** | [原始 JSON](service-api-functional-srt-20261209.json) 與 [WAV](service-api-functional-srt-20261209.wav)：4/4、超時 0、推論錯誤 0、1,543,500 影格，SHA-256 `6a58aa16350d077c9c70344210ee006b6f5e6489cba3ae397bad2e58d7f770ef` 與既有 `mac-mvp-srt-aligned.json` 相同。 |
| Performance：Mac CPU | **PARTIAL** | 16 句加權 RTF 10.369（原基線 9.894）；四段 SRT 202.579 秒（原基線 194.005 秒）。逐句資源、RTF 及 SRT 對齊在原始 JSON；正式門檻尚未核准，不推定效能 PASS。 |
| Functional／Performance：Windows CUDA 與 CPU Fallback | **NOT_RUN** | 此次主機為 macOS arm64，不能代替 Windows RTX 5080 Laptop 實測；依 [Windows 指南](../windows-deployment.md)在目標機保存原生 CUDA、`auto` Fallback、16 句及 SRT 證據。 |
| Security | **FAIL** | 沿用 C-P0 及 R2 安全稽核結論，未執行新一輪全面盤點，也未將已知公告改判 PASS；受控地端開發可繼續，正式安全驗收前不得公開部署。 |
| Service API 假引擎獨立 HTTP Client | **PASS** | `python3 -m unittest tests.test_service_api tests.test_service_api_jobs -q`：Phase A 與 Job API 2 tests；覆蓋認證、跨呼叫端 404、輸入錯誤與容量上限、文字／四段 SRT、WAV 解碼、queued 取消、重啟後結果與下載。假引擎結果只驗證 HTTP 契約。 |
| Service API 真實模型獨立 HTTP Client（Mac CPU） | **PASS** | [原始 JSON](service-api-c-http-real-20261209.json)：文字 `done`、127,488 影格；四段 SRT `done`、4/4、1,543,500 影格。兩者均經 HTTP 下載並以 WAV decoder 核對 22,050 Hz 單聲道 PCM16，`actual_device=cpu`。隔離 Python 3.12 組合環境使用既有唯讀模型資產，未修改原 Python 3.10 模型環境。 |

HTTP 的 SRT WAV SHA-256 與獨立固定 SRT 基線不同；HTTP 測試未重設模型隨機種子，故只按完整性、格式、時間軸與裝置契約判定，固定回歸仍以獨立 SRT 測試為準。假引擎及 Mac CPU 不代替 Windows CUDA 證據。若開發中發現可直接利用的重大漏洞，立即優先處理；MVP 功能完成後再集中做 Security Hardening。
