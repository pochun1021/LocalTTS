# API Reference（現行實作）

來源：`localtts/web.py`、`localtts/core.py`、`scripts/localtts.py`。服務基底位址為 `http://127.0.0.1:8765`（`--port` 可改）；僅接受 `Host: 127.0.0.1` 或 `Host: 127.0.0.1:<實際埠>`。沒有版本前綴、`/health`、`/openapi.json` 或正式外部 API 認證。服務用 `ThreadingHTTPServer`；各請求可並行處理，但生成工作只有一槽。

| Method / Path | 用途 | 成功 | 失敗 |
| --- | --- | --- | --- |
| `GET /` | Web UI HTML；含 `localtts-token` meta | 200 `text/html` | Host 不符 403 |
| `GET /app.js`, `GET /style.css` | UI 靜態檔 | 200 | Host 不符 403 |
| `GET /status` | 全域工作快照 | 200 JSON | Host 不符 403 |
| `GET /download` | 目前完成工作的 WAV | 200 `audio/wav` | 尚無結果、失敗或逾期 404；Host 不符 403 |
| `GET /favicon.ico` | 空圖示 | 204 | Host 不符 403 |
| `POST /jobs` | 非同步啟動一份 SRT | 202 `{"state":"running"}` | 輸入錯誤 400；已有工作 409；Host／token 不符 403；路徑或 Content-Type 不符 404 |

`POST /jobs` 的 body 是**原始 SRT bytes**，不是 JSON 或 multipart；必須使用 `Content-Type: application/octet-stream`、`Content-Length` 及 `X-LocalTTS-Token`。token 從同機 `GET /` 的 HTML meta 取得，每次服務啟動都會改變。JSON 回覆使用 UTF-8。`GET` 不需 token，但需符合 Host 檢查；因此此 token 不能當成跨主機安全邊界。

## 輸入契約

- 最多 1 MiB 原始 bytes；SRT 最後一段結束時間不得超過 10 分鐘。空檔、非 UTF-8／UTF-8 BOM、無效時間戳、倒序、重疊或空文字會回 400。提交前完整解析，拒絕時不啟動推論。
- 編號需為數字；時間格式 `HH:MM:SS,mmm --> HH:MM:SS,mmm`；多行字幕可用。不能指定模型、聲線、語速或輸出格式。成功 WAV 為 22050 Hz、單聲道、16-bit PCM，時間軸結尾依最後字幕結束時間。
- 已完成結果可被下一次提交取代；失敗不提供部分 WAV。完成後一小時 TTL 由 `GET /status` 或 `GET /download` 懶清理；沒有檔案型結果或定期清理工作。

## 狀態 JSON

狀態是**單一全域工作**，沒有 `job_id`。欄位依狀態變化：

| 狀態 | 欄位與型別 | 說明 |
| --- | --- | --- |
| `idle` | `state: string`, `processed: integer`, `total: integer`, `overflow_count: integer` | 初始或 TTL 清理後，三個計數皆為 0 |
| `running` | 同上 | `processed` 與 `overflow_count` 隨段落更新；`total` 為解析段數 |
| `done` | `state`, `processed`, `total`, `overflow_count`, `overflows: array`, `errors: array`, `segments: array`, `sample_rate: integer`, `speed_adjustment: string`, `wav_frames: integer`, `wav_duration_ms: number`, `leading_silence_ms: number|null`, `trailing_silence_ms: number`, `device: string`, `components: object`, `device_events: array` | 完整 WAV 可於 `/download` 取得 |
| `failed` | 通常含 render 報告欄位及 `device`、`components`、`device_events`；未處理例外時至少含 `state`, `processed`, `total`, `overflow_count`, `errors` | 不保證所有診斷欄位皆存在；不得下載部分結果 |

`overflows[]` 含 `number`, `available_ms`, `actual_ms`, `excess_ms`；`errors[]` 含 `number`（逐段錯誤）及 `reason`，工作層例外可能只有 `reason`。`segments[]` 每項含 `number`, `requested_start_ms`, `placed_start_frame`, `duration_ms`, `raw_duration_ms`, `trimmed_leading_ms`, `generation_seconds`, `rtf`, `detected_onset_ms`, `onset_deviation_ms`, `detected_end_ms`。這是目前程式輸出的欄位集合，非固定版本的公開相容性保證。

## 錯誤、逾時與裝置

HTTP 400／409 的 body 為 `{"error":"..."}`；403、404 為純文字，不能一律以 JSON 解析。服務沒有應用層 request timeout、Job 最長執行時間、取消或重試 API；呼叫端需為連線、輪詢及總等待時間自行設定期限。`202` 只表示背景工作已啟動。服務若在執行中結束，記憶體中的狀態與 WAV 會遺失。
目前非數字的 `Content-Length` 未轉成受控 400，可能直接中斷該次請求；整合端應送出正確整數長度，並將此列為後續 API 錯誤處理缺口。

`serve --device auto` 在可用 CUDA 時優先 GPU，否則選 CPU；只對辨識出的不支援 CUDA 算子以新的純 CPU 模型重試，其他 CUDA 錯誤會讓工作失敗。`device` 與 `device_events` 用於辨別實際執行裝置與回退原因，CPU 完成不能算 CUDA 通過。服務載入模型採 lazy load，首次工作可能較慢；模型載入失敗會成為 `failed`。`--device cuda:0` 不回退。Web 服務必須明確加 `--experimental-candidate`，因目前沒有經人工核准的預設聲線。

可執行範例見 [Integration Guide](api-integration.md)，機器可讀契約見[手工核對的 OpenAPI](openapi.yaml)。
