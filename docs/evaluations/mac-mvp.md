# Mac mini M4 MVP 技術驗證（2026-12-09）

## 範圍與狀態

本輪在 macOS arm64 Mac mini M4、32 GB RAM，使用既有 BreezyVoice 資產與 Python 3.10／PyTorch 2.3.1 環境實測。權重與參考 WAV SHA256 均與 [既有 B1 manifest](breezyvoice-p0b3-b1-audio/manifest.json)相符。預設 `auto` 因既有原生 MPS HiFT `aten::unfold_backward` FAIL 而明確選擇 CPU；本輪沒有重試 MPS、Hybrid MPS 或 Windows CUDA。所有下列 `PASS` 都只表示該項技術檢查成功，不等於口音、授權、音質或產品驗收已核准。

| 檢查 | 狀態 | 實測結果 |
| --- | --- | --- |
| 單句 smoke | **PASS（Mac CPU）** | `tw_terms`，22050 Hz WAV 104,960 影格、4.76 秒；生成 49.52 秒，RTF 10.40，峰值 RAM 10.58 GB。原始 [JSON](mac-mvp-smoke.json)；WAV SHA256 與 [16 句同句音訊](mac-mvp-audio/mac-mvp-benchmark-final-tw_terms.wav)相同。 |
| 固定 16 句 | **PASS（Mac CPU）** | 16/16 可讀 WAV，總音訊 90.38 秒，累計生成 894.25 秒，加權 RTF 9.89，單句 RTF 8.64–17.50，峰值 RAM 10.34 GB；VRAM 不適用。原始 [JSON](mac-mvp-benchmark-final.json) 與 [16 句 WAV](mac-mvp-audio/)；逐檔 SHA256 已核對。 |
| 四段 SRT CLI | **PASS（Mac CPU，技術流程）** | 4/4、超時 0、錯誤 0；70 秒 WAV、22050 Hz、單聲道 PCM16；生成 194.01 秒、峰值 RAM 9.00 GB。原始 [JSON](mac-mvp-srt-aligned.json) 與 [WAV](mac-mvp-srt-aligned.wav)。 |
| 本機 Web UI 實際模型 | **PASS（Mac CPU，技術流程）** | Playwright 上傳同一四段 SRT，觀察進度 0/4、1/4、2/4、3/4、4/4；完成後連結可下載 70 秒、22050 Hz、單聲道 PCM16 WAV。原始 [狀態 JSON](mac-mvp-web-status.json)、[下載 WAV](mac-mvp-web.wav)、[處理中](mac-mvp-ui-progress.png)與[完成畫面](mac-mvp-ui-complete.png)。 |
| Windows RTX 5080 Laptop CUDA | **NOT_RUN** | 本工作階段沒有 Windows 主機與 CUDA 實測；請依 [部署文件](../windows-deployment.md)執行。 |
| 實際斷網完整流程 | **NOT_RUN** | 本輪設定了 Hugging Face／Transformers 離線環境變數，但未切斷主機網路；不得宣稱已驗證離線。 |
| 台灣華語口音、聲線權利、對齊容許值與語速 | **PARTIAL** | 技術輸出與數值已提供；人工聽測、授權與容許值尚未核准，語速調整維持關閉。 |

瀏覽器下載 WAV 的 SHA256：`6a58aa16350d077c9c70344210ee006b6f5e6489cba3ae397bad2e58d7f770ef`；影格數與 Web 狀態 JSON 的 1,543,500 影格一致。

## 字幕起點偏差

第一次完整 SRT 在原始模型片段的可聽起點有 88.93–866.98 毫秒前導延遲；[原始 JSON](mac-mvp-srt.json) 與 [WAV](mac-mvp-srt.wav)保留。依 PCM 振幅大於 64 的首個影格偵測前導靜音，保留 50 毫秒前緣後移除剩餘靜音，無須截斷高於門檻的語音影格。合成音訊回歸測試驗證裁切範圍與後段影格保留。

| 段落 | 原始起點偏差 | 移除前導靜音 | 修正後波形起點偏差 |
| --- | ---: | ---: | ---: |
| 1 | 213.33 ms | 163.31 ms | 50.02 ms |
| 2 | 866.98 ms | 816.96 ms | 50.02 ms |
| 3 | 774.92 ms | 724.90 ms | 50.02 ms |
| 4 | 88.93 ms | 38.91 ms | 50.02 ms |

修正後 WAV 前置靜音為 1050.02 毫秒、尾端靜音 14462.72 毫秒，整體仍到最後字幕結束時的 70 秒。網頁實測四段同樣約 50.02 毫秒。這是波形門檻量測，**不是人工確認的可聽起點**；仍需抽聽和核准容許值，故 OpenSpec 4.1／6.2 未標完成。

## 可重跑命令與限制

本機測試使用 `models/breezyvoice-p0b2/.venv/bin/python scripts/localtts.py` 的 `smoke`、`benchmark`、`srt` 與 `serve --experimental-candidate` 模式。16 句輸入來自 [固定 fixture](../../tests/fixtures/breezyvoice_p0b2_r4.json)，SRT 來自 [四段 fixture](../../tests/fixtures/tts_zh_tw_mvp.srt)。`smoke`／`benchmark` 以逐句固定 seed 1986 起算；SRT 尚未固定抽樣 seed，不應要求與本輪 WAV 位元組完全一致。所有原始 JSON 保留原執行時相對 `outputs/` 的路徑；本目錄同名 WAV 為後續複製，SHA256 已比對。瀏覽器用替身引擎驗證兩段超時會一次呈現且無下載，保留 [Playwright DOM 快照](mac-mvp-ui-overflow.yml)；該部分不能替代真實模型的緊湊字幕聽測。
