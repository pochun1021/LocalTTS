# API Integration Guide（目前僅同機）

## 能力與連線邊界

目前 `scripts/localtts.py serve` 使用 Python 標準庫 `ThreadingHTTPServer`，固定監聽 `127.0.0.1`。Web UI 與 HTTP 呼叫端必須在**同一台主機**。跨主機、容器網路或區網直接連線、正式服務認證與權限控管均未實作。`X-LocalTTS-Token` 是服務啟動時產生、由 `GET /` 頁面提供的本機 UI token；它不是外部系統憑證。不要把目前的 loopback 端點直接公開或以反向代理當成已具正式 API 安全性。

已實作的流程是 `POST /jobs` 提交 SRT bytes → `GET /status` 輪詢全域唯一工作 → `GET /download` 下載完成 WAV。工作在背景執行，所以 POST 回覆 `202` 不代表生成成功。一次只能有一件執行中的工作；下一次提交會取代上一份完成結果。狀態及 WAV 只在服務記憶體中，服務重啟即消失，完成後一小時由下一次狀態或下載請求觸發清理。沒有 Job ID、佇列、取消、持久化或按 Job 查詢／下載。長篇 SRT 另受 1 MiB 與 10 分鐘時間軸上限限制。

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

這個範例不適合多個獨立呼叫端同時使用：`/status` 與 `/download` 沒有 Job ID，可能讀到別人的結果。正式跨系統整合前須先完成隔離、認證及清理設計；提案見 [OpenSpec 變更](../openspec/changes/service-api-integration/proposal.md)。
