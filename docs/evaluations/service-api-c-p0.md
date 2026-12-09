# Service API C-P0 前置關卡：FAIL

日期：2026-12-09。執行主機為 macOS arm64；只使用 `/private/tmp/localtts-b-r1-py312-venv` 隔離 Python 3.12.13 候選及既有唯讀 BreezyVoice 模型資產。原 `models/breezyvoice-p0b2/.venv`、模型權重、Web UI 及 Windows 部署流程均未修改。此關卡未通過；C0–C2、Job HTTP 路由、strict validation、完整回歸與 PR 更新均未執行。

## 推論與基線

| 檢查 | C-P0 結果 | 既有 Mac CPU 基線 |
| --- | --- | --- |
| 固定 `tw_terms` 單句 | **PASS（僅此項）**：CPU、104,960 影格、22,050 Hz、4.760 秒、生成 51.87 秒、RTF 10.90；WAV SHA-256 `89003e375b87e1541b4aeb9a1b8e24a6cd17bac8bc3b15bd69972901101b9b00` | 同一 WAV SHA-256、影格數與時長；生成 49.52 秒、RTF 10.40 |
| 固定 16 句 | **PARTIAL**：發現安全公告後主動中止，僅 `tw_terms` 已完成；不能判斷 16 句回歸 | 16/16、加權 RTF 9.89 |
| 四段 SRT | **NOT_RUN**：安全關卡已失敗 | 4/4、70 秒、22,050 Hz PCM16 WAV |

原始輸出：[安全候選單句 JSON](service-api-c-p0-smoke-py312.json)、[WAV](service-api-c-p0-smoke-py312.wav)、[16 句中止 JSON](service-api-c-p0-benchmark-interrupted.json)。JSON 保留執行時 `/private/tmp` 路徑，WAV 複本保存於本目錄。第一次模型載入因缺少上游依賴 `gdown` 而失敗的[原始 JSON](service-api-c-p0-initial-import-fail.json)也保留；補入上游固定的 5.1.0 後單句成功，但安全查核發現該版有公告，故改在同一隔離候選中試驗修補版 5.2.2，重跑單句仍成功且 WAV 與基線位元組相同。

## 相依套件與安全查核

- 候選固定 FastAPI 0.163.2、Starlette 1.3.1、Pydantic 2.14.4、Uvicorn 0.27.0.post1、Torch／torchaudio 2.3.1、onnxruntime 1.22.1、`gdown==5.2.2`。完整版本見 [`pip freeze --all` 鎖定](service-api-c-p0-py312.lock)；`pip check` exit 0。這只證明已安裝套件宣告相容，不能證明沒有安全漏洞或完整推論通過。
- 上游固定 `gdown==5.1.0` 受到 [GHSA-76hw-p97h-883f](https://github.com/advisories/GHSA-76hw-p97h-883f) 影響，首個修補版為 5.2.2。上游其他 pin 亦未被原樣修改；此覆寫只發生在隔離 venv。
- 對完整候選鎖定執行 `pip-audit 2.10.1 --no-deps --disable-pip`，exit 1；[原始 JSON](service-api-c-p0-audit.json)記錄 **10 個套件、103 筆已知公告**：diffusers 0.32.0（5）、fsspec 2024.12.0（1）、hydra-core 1.3.2（2）、lightning 2.2.4（9）、pip 25.0.1（12）、protobuf 4.25.8（2）、pyarrow 18.1.0（2）、setuptools 80.9.0（3）、torch 2.3.1（24）、transformers 4.44.2（43）。其中建置工具與推論套件一併列示；公告數不等於本服務可被利用的缺陷數。未逐項判定可利用性，也未擅自升級可能改變推論輸出的模型堆疊。

**C-P0：FAIL。** 目前無法確認安全的版本鎖定組合，16 句和 SRT 也未完成；依關卡規則停止。這次結果不構成 Windows CUDA、容量、口音、音質或正式產品驗收。
