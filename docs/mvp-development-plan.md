# LocalTTS MVP 開發與驗收計畫（2026-12-09，Mac 先行）

## 現況與證據

- Phase A、B、B-R1 已完成其記載的基礎與內部 Job 管理驗收；C0–C2 的受控 loopback Job API 已完成 Mac 本機假引擎與真實模型 HTTP 驗收，Windows CUDA 與跨主機仍待驗證。各 Gate 的結果見[分離驗收紀錄](evaluations/service-api-mvp-gates-20261209.md)。
- [C-P0](evaluations/service-api-c-p0.md) 的 Security Gate 為 **FAIL**；[R2](evaluations/service-api-c-p0-r2.md) 仍有 9 套件、91 筆公告紀錄。C-P0、R1、R2 及既有 R3 JSON／lock／WAV 試驗證據保留原狀。公告數不等於可利用漏洞數，也不構成安全 PASS。
- C-P0-R3 依賴升級與漏洞修補暫停。現有可運作模型環境、模型資產、Mac CPU 基線及依賴鎖定不修改；不再以全面漏洞盤點作為繼續 MVP 開發的先決條件。
- 執行順序改為先完成所有可在 Mac 開發及驗證的 Phase D／E、MVP 整合與功能回歸，再以單一部署候選 commit 統一部署 Windows。Windows 專屬 CUDA／CPU、跨主機及瀏覽器實機證據在執行前一律 NOT_RUN；不作 Phase D／E 開發前置條件。

## 執行順序

1. **Mac 功能完成**：保留已驗證的 C0–C2；完成 Phase D 舊 UI 路徑遷移、共用唯一 Worker 與隔離，Phase E 明確遠端啟用、TLS 與文件認證；在 Mac 用假引擎、獨立 HTTP Client、真實 CPU 模型及瀏覽器完成可測範圍的整合回歸。實際跨主機仍另列待驗。
2. **部署候選**：整合 Windows 非管理員安裝、套件 overlay、模型及驅動檢查、Web UI／Service API 啟動與完整驗收腳本；同步 OpenSpec、tasks、文件與 PR。候選 commit 僅表示程式與 Mac 測試完成，不代表 Windows 通過。
3. **Windows 實機 Functional／Performance Gate**：在 RTX 5080 Laptop 執行原生 CUDA、`auto` GPU First／受控 Fallback、強制 CPU 的單句、固定 16 句、SRT、真實 HTTP 與 Web UI；回收 RTF、RAM、VRAM、WAV、字幕對齊及抽聽。Mac 或替身引擎成功不能代替 Windows PASS。門檻尚未核准或平台未測時標 PARTIAL／NOT_RUN。
4. **Security Gate**：既有 FAIL 維持；受控地端開發可繼續。若發現可直接利用的重大漏洞，立即優先修補並做必要回歸。正式安全驗收及模型／聲線權利核准前，不對外公開部署。
5. **MVP 功能完成後 Security Hardening**：目前暫停。日後在隔離環境集中處理 R3 依賴升級、漏洞修補及可利用性，再重跑固定 16 句、SRT、Windows 裝置、HTTP 與安全回歸。保留原始依賴鎖與全部歷史證據；只有完整證據支持時才重判 Security Gate。

各 Gate 使用 **PASS／FAIL／PARTIAL／NOT_RUN** 明確記錄，互不代判。受控地端功能開發不逐階段等待人工核准；模型選型、聲線權利、效能門檻與公開部署的原有核准條件仍適用。實際阻斷問題保留證據並回報。
