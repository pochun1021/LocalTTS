# API Integration Guide（部署候選）

## 能力與連線邊界

`scripts/localtts.py serve` 的 Web UI 現由 FastAPI 承接；受控 v1 Job API 與 UI 可共用同一 JobStore Worker。預設仍只監聽 `127.0.0.1`。舊 UI 路徑只允許 loopback peer 與原 Host，並保留其單一工作槽；`X-LocalTTS-Token` 由 `GET /` 提供，只供本機 UI 使用，不能作 v1 API 憑證。v1 API 使用每呼叫端獨立 API key、Job ID 與所有權授權。跨主機模式需要明確啟用及 TLS；目前只有 Mac TLS loopback 程式驗證，實際跨主機與 Windows 驗收仍未執行，不得宣稱正式對外可用。

舊 UI 的流程仍是 `POST /jobs` 提交 SRT bytes → `GET /status` 輪詢 UI 工作 → `GET /download` 下載完成 WAV。`202` 只表示已接受；同時只可有一件 UI 工作。UI 與 API 共用唯一推論 Worker，容量額滿時舊 UI 回 `409`。舊狀態及下載只顯示 UI 工作，不顯示 v1 API Job。UI 重新啟動後不恢復舊單槽視圖；完成結果依所設定的 Job 保留期限清理。SRT 維持 1 MiB 與 10 分鐘時間軸限制。

## PowerShell 與 curl.exe

先按 [Windows 部署指南](windows-deployment.md)啟動 Web UI／服務。以下範例在**同機 PowerShell** 執行；示範檔可換成自己的 UTF-8 SRT。

```powershell
$base = 'http://127.0.0.1:8765'
$page = (Invoke-WebRequest -Uri "$base/" -UseBasicParsing).Content
$token = [regex]::Match($page, '<meta name="localtts-token" content="([^"]+)"').Groups[1].Value
if (-not $token) { throw 'LocalTTS token not found' }
curl.exe -i -X POST "$base/jobs" -H 'Content-Type: application/octet-stream' -H "X-LocalTTS-Token: $token" --data-binary '@tests/fixtures/tts_zh_tw_mvp.srt'
curl.exe -i "$base/status"
# 只有 status.state 為 done 時才下載；failed 時檢查 errors / overflows。
curl.exe -f "$base/download" -o localtts.wav
```

請以固定間隔輪詢，並在呼叫端設定自己的總等待期限；服務端沒有公開的同步生成逾時設定或自動取消機制。逾時後不要假設工作已停止。若 `POST` 收到 `409`，先等目前工作結束；也不要讓多個整合端同時使用此全域工作槽。

## Python 標準庫範例

```python
import html
import json
import re
import time
from pathlib import Path
from urllib.request import Request, urlopen

base = 'http://127.0.0.1:8765'
with urlopen(base + '/', timeout=10) as response:
    page = response.read().decode('utf-8')
token = html.unescape(re.search(r'<meta name="localtts-token" content="([^"]+)"', page).group(1))
data = Path('tests/fixtures/tts_zh_tw_mvp.srt').read_bytes()
request = Request(base + '/jobs', data=data, method='POST', headers={
    'Content-Type': 'application/octet-stream', 'X-LocalTTS-Token': token,
})
with urlopen(request, timeout=30) as response:
    assert response.status == 202
deadline = time.monotonic() + 600  # 呼叫端自訂期限，並非服務保證
while time.monotonic() < deadline:
    with urlopen(base + '/status', timeout=10) as response:
        job = json.load(response)
    if job['state'] == 'done':
        with urlopen(base + '/download', timeout=30) as response:
            Path('localtts.wav').write_bytes(response.read())
        break
    if job['state'] == 'failed':
        raise RuntimeError(job.get('errors') or job.get('overflows'))
    time.sleep(2)
else:
    raise TimeoutError('Caller deadline exceeded; server job may still be running')
```

這個舊路徑範例僅供同機單一 UI 工作使用。多個獨立呼叫端應使用下方 v1 Job ID 與 API key；正式公開部署仍須完成安全、權利與目標平台驗收。規格見 [OpenSpec 變更](../openspec/changes/service-api-integration/proposal.md)。

# 實驗性 v1 Job API（受控部署候選）

Job API 須明確提供資料目錄、每呼叫端 API key 雜湊檔、容量設定及 `--experimental-candidate` 才會開啟；不提供這些參數時仍只有健康與文件路由。先以 `python -m localtts.api_keys --file <使用者私有路徑>/keys.json --client <呼叫端ID>` 建立 256-bit key；只顯示一次原始 key，檔內僅存 SHA-256。各呼叫端使用 `Authorization: Bearer <key>`，別人的 Job 與不存在的 ID 都回 404。不得將 key 放在 URL、原始碼或日誌。

容量 JSON 須由操作者提供 `max_active`、`max_input_bytes`、`max_disk_bytes`、`queue_seconds`、`run_seconds`、`retain_seconds`、`tombstone_seconds` 七個正數；Windows 實測與整合需求核准前不提供正式預設值。啟動範例：`python -m localtts.service_api --port 8766 --data-dir <私有資料目錄> --keys-file <keys.json> --limits-json <limits.json> --experimental-candidate`。預設僅綁 `127.0.0.1`；請使用含既有模型依賴與 Service API 依賴的已驗證環境，模型資產預設在 `models/breezyvoice-p0b2`。啟用 UI 時 `retain_seconds` 至少須為 3600，以維持原一小時結果期限，否則服務拒絕啟動。

`POST /v1/jobs/text` 接受 `{"text":"..."}`；`POST /v1/jobs/srt` 接受 `Content-Type: application/x-subrip` 的原始 UTF-8 SRT。成功接受回 202、Job ID 及 `Location`；`GET /v1/jobs/{id}` 查狀態、`GET /v1/jobs/{id}/audio` 下載完成 WAV、`POST /v1/jobs/{id}/cancel` 取消。排隊／未完成音訊回 409，已逾期回 410，容量滿回 429。獨立 HTTP Client 的假引擎、Mac 真實模型及 Windows CUDA 結果須分開記錄。

跨主機模式需同時指定 `--enable-remote --host <IP> --certfile <TLS 憑證> --keyfile <私鑰>`，且前述 Job API 設定完整；缺件或憑證無效時拒絕啟動。Uvicorn 直接終止 TLS，無條件信任的 proxy header 不啟用。跨主機的 `/docs`、`/openapi.json` 及本機 Swagger 資產使用 HTTP Basic challenge：使用者名稱為呼叫端 ID，密碼為該呼叫端 API key；Swagger 內的 Job 呼叫另以 Bearer key 授權。舊 UI 路徑只接受 loopback peer，遠端偽造本機 Host 仍回 403。不要在 URL 或伺服器參數中傳 key。Windows 非管理員啟動腳本與證據回收見 [Windows 指南](windows-deployment.md)。
