# Windows RTX 5080 Laptop 部署與驗證

## 前提與證據界線

本文件是可在 Windows 主機執行的操作步驟。Mac 上的程式測試不證明 Windows CUDA 或 GPU 記憶體門檻已通過。先確認 NVIDIA Driver、Python 3.10 與 Git；依 [PyTorch 官方安裝選擇器](https://pytorch.org/get-started/locally/)選擇支援目前驅動與 RTX 5080 的穩定 CUDA wheel 版本。`setup_windows_mvp.ps1` 的 `TorchVersion` 必須明確指定，避免舊版 CUDA 11.8 wheel 被誤用。

```powershell
git pull --ff-only origin main
nvidia-smi
py -3.10 --version
& .\scripts\setup_windows_mvp.ps1 -TorchVersion '<官方 wheel 版本>' -TorchIndexUrl 'https://download.pytorch.org/whl/cu128'
$python = '.\models\breezyvoice-mvp\.venv\Scripts\python.exe'
& $python -c 'import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available(), torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0), torch.cuda.get_arch_list())'
```

安裝腳本建立獨立 venv，拒絕覆寫既有環境，並保存 `models/breezyvoice-mvp/pip-freeze.txt`。若 GPU kernel 或依賴不相容，保留原錯誤，勿以 CPU 成功冒稱 CUDA 成功。

## 準備模型資產（需要網路）

以下腳本固定 BreezyVoice 程式來源、權重、g2pW 與 BERT tokenizer revision；會核對既有基準的模型與參考音訊 SHA256。模型放在 Git 忽略的 `models/breezyvoice-p0b2/`，不提交權重。

```powershell
& $python scripts/prepare_windows_model.py
```

準備完成後可中斷網路再執行推論。程式設定 Hugging Face／Transformers 為離線，缺資產即明確失敗；真正的斷網驗證仍須在 Windows 實機執行並保存紀錄。

## 連續測試與啟動

```powershell
& .\scripts\run_windows_mvp.ps1 -OutputDir 'outputs/windows-mvp-20261208'
```

腳本先跑明確 `cuda:0` 單句探針並保存 `cuda-smoke.json`。原生 CUDA 通過後，以 CUDA 接續單句、固定 16 句 `benchmark`、四段完整 `srt`；若原生 CUDA 失敗，保留失敗 JSON，再用 `auto` 依受控回退契約測試，只有辨識到不支援的 CUDA 算子才可能改以 CPU 完成。每階段產出 JSON、WAV 與 console transcript；回退也失敗時停止後續階段。輸出目錄不可預先存在，避免覆寫證據。若需要單獨重跑，使用新輸出路徑，例如：

```powershell
& $python scripts/localtts.py smoke --device cuda:0 --output outputs/smoke-new.json
& $python scripts/localtts.py benchmark --device cuda:0 --output outputs/benchmark-new.json
& $python scripts/localtts.py srt --device cuda:0 --input tests/fixtures/tts_zh_tw_mvp.srt --output outputs/srt-new.json
```

查看各 JSON 的 `actual_device`、`components`、`device_events`、逐句 `generation_seconds`、`rtf`、`peak_vram_bytes`、`peak_ram_bytes` 與 WAV `sha256`。SRT 編排依 PCM 振幅超過 64 的第一個影格偵測模型前導靜音，移除超出 50 毫秒前緣的部分；`timeline.segments[].trimmed_leading_ms` 記錄移除量，`onset_deviation_ms` 記錄編排後起點偏差。須再以波形與抽聽確認可聽語音起點及前緣未被切斷。`timeline.leading_silence_ms`、`trailing_silence_ms` 與 WAV 影格數用於完整性核對。尚未訂定人工核准容許值，勿只因 JSON `PASS` 就宣稱聲學對齊或台灣華語品質已驗收。

若 CUDA 算子不支援，`--device auto` 會在 `device_events` 保留原始錯誤與堆疊後，以新的純 CPU 模型重試；成功結果必須標示 `actual_device: cpu`，不可當作原生 CUDA 通過。明確指定 `--device cuda:0` 則不回退，可保留純 CUDA FAIL 證據。其他 CUDA 錯誤會停止。可另以 `--device cpu` 做獨立備援測試；目前不自動將 HiFT 等模型元件移往 CPU，也不進行 Hybrid MPS 研究。

測試完成後啟動本機 UI：

```powershell
& $python scripts/localtts.py serve --device auto --experimental-candidate --port 8765
```

`--experimental-candidate` 明示使用尚未完成口音、聲線權利與授權核准的技術候選；省略時服務拒絕啟動，不會把候選冒充已核准預設聲音。在同一主機開啟 `http://127.0.0.1:8765/`，上傳 SRT、觀察已處理／總段落／超時數及下載 WAV。服務不開放區網連線。請用 `tests/fixtures/tts_zh_tw.srt` 驗證緊湊字幕的超時處理；失敗時頁面不得提供完成下載。完成驗收時保存瀏覽器操作、音訊抽聽、斷網狀態及 WAV 資料。Windows 實測前，這些項目狀態仍為 `NOT_RUN`。
