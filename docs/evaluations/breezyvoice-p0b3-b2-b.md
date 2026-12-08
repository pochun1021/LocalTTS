# P0-B3-B2-B：MPS 單句相容性驗證

## 判定

**原生 MPS：FAIL。** PyTorch 2.3.1 在 HiFT 遇到未實作的 `aten::unfold_backward`。模型載入、LLM、Flow 均完成；原生 MPS 未產生 WAV。保留的 [原生 MPS 原始量測](breezyvoice-p0b3-b2-b-mps-native.json)含完整 traceback。開啟 fallback 後產生有效 WAV，這僅是診斷結果，不視為原生 MPS PASS。

固定輸入為 16 句 R4 fixture 中的 `tw_terms`：「這杯珍珠奶茶半糖去冰，總共八十五元。」沿用 B1 TN 計畫的 `tts_derived_input`、seed 1986、模型權重、參考聲線與推論預設參數。`main` HEAD 為 `b9a1a64cef11529495206c0152941107afc81903`；來源與檔案雜湊均寫在 JSON。只在獨立驗證腳本中以 subclass 注入明確 CPU／MPS 裝置選擇，上游模型及原有 CPU 程式碼未修改。Frontend、G2PW 和 ONNX 保持 CPU。

| 階段 | CPU（ms） | 原生 MPS（ms） | MPS fallback（ms） |
| --- | ---: | ---: | ---: |
| 載入 LLM | 293.4 | 621.9 | 561.3 |
| 載入 Flow | 73.3 | 777.3 | 798.3 |
| 載入 HiFT | 13.8 | 142.3 | 140.1 |
| LLM | 18406.2 | 30186.6 | 23404.8 |
| Flow | 28243.1 | 12262.5 | 16345.2 |
| HiFT | 672.8 | **FAIL，3631.9** | 1015.7 |
| 推論合計 | 49765.1 | **FAIL，48726.3** | 43280.7 |

耗時以 `perf_counter_ns` 計算，MPS 階段前後呼叫 `torch.mps.synchronize()`。各階段的輸入／輸出裝置、dtype、shape、前後記憶體與原始毫秒數見 JSON。三個模型載入階段的首個參數均為 `torch.float32`，Flow 與 HiFT 輸出亦為 `torch.float32`；LLM 輸出是離散 token，dtype 為 `torch.int64`。CPU 執行的 RSS 高水位為 10,608,934,912 bytes；原生 MPS 執行的 RSS 高水位為 5,856,362,496 bytes，HiFT 失敗後 MPS driver allocated memory 為 29,433,413,632 bytes。這些是單次量測，不代表效能比較或穩態記憶體。

顯式搬移：checkpoint 以 `map_location` 讀至所選裝置、模型 `.to(device)`；Frontend 的 CPU tensor 於模型推論入口 `.to(device)`；成功時 HiFT 輸出 `.cpu()` 供 WAV 寫入。fallback 啟用後，PyTorch 可將未支援算子轉至 CPU；本次沒有逐筆量測框架內部搬移，因此不能宣稱全程原生 MPS。原生 MPS 失敗時沒有 HiFT 至 CPU 的輸出搬移。

| 輸出檢查 | CPU | MPS fallback |
| --- | ---: | ---: |
| 格式／子格式 | WAV／FLOAT | WAV／FLOAT |
| 取樣率 | 22050 Hz | 22050 Hz |
| 長度 | 4.7020 秒 | 4.5047 秒 |
| 有限數值 | PASS | PASS |
| 峰值絕對值 | 0.4767 | 0.3175 |
| 非靜音 | PASS | PASS |

兩個 WAV 均為原推論流程輸出的 IEEE float WAV；以 `soundfile` 可解碼並完成上述檢查。主機的 Python 3.10 標準函式庫 `wave` 不支援此格式碼 3，因此該工具無法讀取，不代表 WAV 損壞。

原始檔：[CPU JSON](breezyvoice-p0b3-b2-b-cpu.json)、[CPU WAV](breezyvoice-p0b3-b2-b-cpu.wav)、[原生 MPS JSON](breezyvoice-p0b3-b2-b-mps-native.json)、[fallback JSON](breezyvoice-p0b3-b2-b-mps-fallback.json)、[fallback WAV](breezyvoice-p0b3-b2-b-mps-fallback.wav)。

## 重現

從專案根目錄執行。腳本拒絕覆寫既有輸出。MPS 必須在可存取主機 GPU 的環境執行；sandbox 的 macOS sysctl 限制會使 `torch.backends.mps.is_available()` 錯誤地回報 false。

```sh
export HF_HOME=models/breezyvoice-p0b2/hf-cache
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUTF8=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
export MPLCONFIGDIR=/private/tmp/localtts-breezy-mpl XDG_CACHE_HOME=/private/tmp/localtts-breezy-cache
export PYTORCH_ENABLE_MPS_FALLBACK=0
models/breezyvoice-p0b2/.venv/bin/python scripts/verify_breezyvoice_p0b3_b2_b.py --device cpu --output docs/evaluations/breezyvoice-p0b3-b2-b-cpu-RECHECK.json
models/breezyvoice-p0b2/.venv/bin/python scripts/verify_breezyvoice_p0b3_b2_b.py --device mps --output docs/evaluations/breezyvoice-p0b3-b2-b-mps-native-RECHECK.json
export PYTORCH_ENABLE_MPS_FALLBACK=1
models/breezyvoice-p0b2/.venv/bin/python scripts/verify_breezyvoice_p0b3_b2_b.py --device mps --diagnostic-fallback --output docs/evaluations/breezyvoice-p0b3-b2-b-mps-fallback-RECHECK.json
```

第二個指令預期以 exit 1 結束，JSON 保留失敗階段和 traceback；第三個指令僅供 fallback 診斷。沒有執行完整 16 句 benchmark、依賴升級、半精度／快取優化或 CUDA 驗證。
