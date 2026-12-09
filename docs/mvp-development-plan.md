# LocalTTS MVP 開發與驗收計畫（2026-12-09）

## 現況與證據

- Phase A、B、B-R1 已完成其記載的基礎與內部 Job 管理驗收；C0–C2 的受控 loopback Job API 已完成 Mac 本機假引擎與真實模型 HTTP 驗收，Windows CUDA 與跨主機仍待驗證。各 Gate 的結果見[分離驗收紀錄](evaluations/service-api-mvp-gates-20261209.md)。
- [C-P0](evaluations/service-api-c-p0.md) 的 Security Gate 為 **FAIL**；[R2](evaluations/service-api-c-p0-r2.md) 仍有 9 套件、91 筆公告紀錄。C-P0、R1、R2 及既有 R3 JSON／lock／WAV 試驗證據保留原狀。公告數不等於可利用漏洞數，也不構成安全 PASS。
- C-P0-R3 依賴升級與漏洞修補暫停。現有可運作模型環境、模型資產、Mac CPU 基線及依賴鎖定不修改；不再以全面漏洞盤點作為繼續 MVP 開發的先決條件。

## 執行順序

1. **Functional Gate**：沿用現有環境完成 Mac CPU 固定 16 句及四段 SRT，核對基線、WAV、時間軸與實際裝置；在 Windows RTX 5080 Laptop 獨立環境執行原生 CUDA、`auto` GPU First／CPU Fallback 與 CPU 證據。Mac 或替身引擎成功不能代替 Windows CUDA PASS。
2. **Service API C0–C2**：先完成每呼叫端 API key 與所有權，再開放文字與 SRT Job HTTP 路由、狀態、取消、WAV 下載及裝置事件；以獨立 HTTP Client 真正經 loopback 驗證成功、錯誤、隔離、取消、重啟與完整 WAV。假引擎與真實模型結果分開。
3. **Performance Gate**：使用固定 16 句與 SRT 記錄耗時、RTF、RAM／VRAM、字幕對齊及 Fallback 代價；Mac CPU 與 Windows CUDA／CPU 分開判定。門檻尚未核准或平台未測時標 PARTIAL／NOT_RUN，不推定 PASS。
4. **Security Gate**：既有 FAIL 維持；開發限受控 loopback 地端環境。若發現可直接利用的重大漏洞，立即優先修補並做必要回歸。正式安全驗收及模型／聲線權利核准前，不對外公開部署。
5. **MVP 功能完成後 Security Hardening**：在隔離環境集中處理 R3 依賴升級、漏洞修補及可利用性，再重跑固定 16 句、SRT、Windows 裝置、HTTP 與安全回歸。保留原始依賴鎖與全部歷史證據；只有完整證據支持時才重判 Security Gate。

各 Gate 使用 **PASS／FAIL／PARTIAL／NOT_RUN** 明確記錄，互不代判。受控地端功能開發不逐階段等待人工核准；模型選型、聲線權利、效能門檻與公開部署的原有核准條件仍適用。實際阻斷問題保留證據並回報。
