# LocalTTS C-P0-R2：推論 runtime 最小裁剪

日期：2026-12-09。macOS arm64、Python 3.12.13。將既有 `/private/tmp/localtts-b-r1-py312-venv` 複製到 `/private/tmp/localtts-c-p0-r2-candidate`，只改後者；模型權重、BreezyVoice 上游原始碼、正式模型 venv、既有基線與 PR #1 均未修改。所有推論以 `HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1`、現有 `scripts/localtts.py smoke --device cpu` 執行。

## 候選裁剪

| 套件 | 判定 | 候選驗證與原因 |
| --- | --- | --- |
| `hydra-core==1.3.2` | **KEEP；移除 BLOCKED** | 移除後模型載入 FAIL。`cosyvoice.flow.flow_matching` → `matcha.utils.__init__` → `matcha.utils.instantiators` 頂層 `import hydra`；[失敗 JSON](service-api-c-p0-r2-hydra-smoke.json)。已補回原版。 |
| `lightning==2.2.4` | **KEEP；移除 BLOCKED** | 移除後模型載入 FAIL。Matcha 的 `instantiators.py` 頂層匯入 `lightning.Callback`；[失敗 JSON](service-api-c-p0-r2-no-lightning-smoke.json)。已補回原版。 |
| `pyarrow==18.1.0` | **KEEP；移除 BLOCKED** | 移除後模型載入 FAIL。`cosyvoice.yaml` 解析 `cosyvoice.dataset.processor`，該模組頂層匯入 `pyarrow.parquet`；[失敗 JSON](service-api-c-p0-r2-no-pyarrow-smoke.json)。已補回原版。 |
| `setuptools==80.9.0` | **KEEP；移除 BLOCKED** | 移除後模型載入 FAIL。`lightning.fabric` 匯入 `pkg_resources`，由 setuptools 提供；[失敗 JSON](service-api-c-p0-r2-no-build-tools-smoke.json)。已補回原版；它同時是舊版 Whisper 的建置依賴與目前 Lightning 的 runtime 依賴。 |
| `pip==25.0.1` | **REMOVE（候選 runtime）** | 移除後模型載入與 CPU 單句 PASS；[JSON](service-api-c-p0-r2-no-pip-smoke.json)、[WAV](service-api-c-p0-r2-no-pip-smoke-tw_terms.wav)。候選仍可由外部 `uv` 管理，部署時不需內含 pip。 |
| `wheel==0.48.0` | **REMOVE（候選 runtime）** | 再移除後模型載入與 CPU 單句 PASS；[JSON](service-api-c-p0-r2-runtime-smoke.json)、[WAV](service-api-c-p0-r2-runtime-smoke-tw_terms.wav)。列入獨立[建置清單](../../benchmarks/breezyvoice/requirements-build.in)。 |
| Torch／torchaudio `2.3.1`、Transformers `4.44.2`、diffusers `0.32.0` | **KEEP（本輪固定）** | 未升級或裁剪模型堆疊。 |

每次失敗均停在模型載入，沒有生成 WAV；保留原始 traceback 後補回原版，未修改上游。兩次成功單句的 WAV SHA-256 都是 `89003e375b87e1541b4aeb9a1b8e24a6cd17bac8bc3b15bd69972901101b9b00`，104,960 影格、22,050 Hz，與既有 [Mac CPU 基線](mac-mvp.md)及 [C-P0 單句](service-api-c-p0.md)位元組相同。最終[候選套件鎖定](service-api-c-p0-r2-runtime.lock)相對 [C-P0 鎖定](service-api-c-p0-py312.lock)只有 `pip`、`wheel` 兩個套件移除；其他 `diff -u` 差異是名稱正規化。`uv pip check`：112 packages，exit 0。`python3 -m unittest tests.test_localtts -q`：18 tests PASS，涵蓋既有裝置選擇與回退行為；這些替身測試不是 Windows CUDA 實測。

## Build 與 runtime

新增 `benchmarks/breezyvoice/requirements-build.in` 供建置階段記錄 `setuptools`、`wheel` 固定版；`requirements.in` 的 setuptools 註解改為真實 runtime 原因。此輪只驗證已建好的隔離候選在移除 pip／wheel 後可推論，沒有驗證全新環境由建置產物重建，也沒有更改 Windows requirements 或部署腳本。最終 runtime 仍須 `setuptools`；不能把它當純建置工具刪除。

## 重新稽核與風險界線

最終候選以 `pip-audit 2.10.1 --no-deps --disable-pip` 稽核[完整鎖定](service-api-c-p0-r2-runtime.lock)，exit 1；[原始 JSON](service-api-c-p0-r2-audit.json)有 **9 套件、91 筆公告紀錄（依套件與 ID 去重為 63 筆）**。比 C-P0 的 10 套件、103 筆少 `pip` 的 12 筆；`wheel` 原本無公告。以下「未觸及」僅指已測的固定資產、離線 Mac CPU 單句路徑，不能推廣為所有輸入或部署型態均不可利用。

| 尚未修補的固定版 | 紀錄數 | 本輪可達性判斷 |
| --- | ---: | --- |
| diffusers 0.32.0 | 5 | 公告描述 `DiffusionPipeline.from_pretrained` 載入遠端自訂 pipeline；固定本地 BreezyVoice 單句未使用該入口，屬本次路徑未觸及。 |
| fsspec 2024.12.0 | 1 | 公告描述 `ReferenceFileSystem` 解析不可信 Kerchunk JSON；本次路徑未使用，未觸及。 |
| hydra-core 1.3.2 | 2 | 公告描述不可信設定的 `instantiate()` 或 logging `dictConfig()`；本次只經 Matcha 匯入 Hydra，未執行這些入口。 |
| lightning 2.2.4 | 9 | 公告描述 LightningApp API 或 `LightningModule.load_from_checkpoint()`；本次只使用 Matcha 匯入的 Lightning 類別，未啟動上述入口。 |
| pyarrow 18.1.0 | 2 | 公告描述特定 Arrow IPC 檔案讀取；本次只因 YAML 名稱解析匯入 `pyarrow.parquet`，未讀取 Arrow IPC。 |
| setuptools 80.9.0 | 3 | 公告描述 sdist 建置或 Windows legacy wheel 安裝；本次只載入 `pkg_resources`，未執行該操作。建置階段須另行評估。 |
| protobuf 4.25.8 | 2 | `ParseDict()` 巢狀 Any DoS；未追蹤所有轉接依賴的呼叫，**尚未確認**。 |
| torch 2.3.1 | 24 | 涵蓋反序列化與多種運算路徑；未逐項驗證，**尚未確認**。本輪版本固定。 |
| transformers 4.44.2 | 43 | 涵蓋模型／設定載入等路徑；未逐項驗證，**尚未確認**。本輪版本固定。 |

**整體：PARTIAL。** 已證明候選 runtime 可移除 pip／wheel，且相同 CPU 單句輸出保持一致；91 筆公告仍未因版本修補，並未滿足原 C-P0 的安全版本鎖定、16 句、SRT 與 Windows CUDA 驗收。下一步應針對剩餘公告逐項確認固定資產載入與可控輸入邊界，再在隔離候選評估相容修補；C0–C2 與 PR #1 合併維持暫停。
