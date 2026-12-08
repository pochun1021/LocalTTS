# LocalTTS

LocalTTS 依 UTF-8 SRT 時間軸，使用本機 BreezyVoice 產生繁體中文配音 WAV。預設採 **GPU First、CPU Fallback**：偵測到 CUDA 時選用 CUDA；未偵測到相容 GPU 時明示原因並使用 CPU。已知 MPS 原生 HiFT 算子失敗，暫不自動使用 MPS 或 Hybrid MPS。辨識到不支援的 CUDA 算子時，保留原始錯誤並以新的 CPU 模型重試；其他 CUDA 錯誤會停止，不會靜默切換裝置。

目前模型與參考聲線仍屬待人工聽測、授權及 Windows 實機確認的候選。程式可供驗證與部署準備；未實測的 Windows CUDA、完整離線能力與台灣華語品質不可標示為通過。既有 [MPS FAIL 證據](docs/evaluations/breezyvoice-p0b3-b2-b.md)保留。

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
