# P0-B2：BreezyVoice 台灣華語口音聽測準備

日期：2026-12-08（Asia/Taipei）。本輪只建立獨立本機推論環境，從共用語料產生正常語速 WAV，供人工聽測。**台灣華語口音與正式模型選型尚未裁決**；不進行完整效能、語速或 SRT 時間軸驗證。

## 固定來源、授權與本機推論

| 項目 | 查核結果 |
|---|---|
| 權重版本 | [MediaTek-Research/BreezyVoice](https://huggingface.co/MediaTek-Research/BreezyVoice/tree/e33b502e0ac21c16b0ee0d00df66ac3fa737393d) commit `e33b502e0ac21c16b0ee0d00df66ac3fa737393d`；本次只下載 `cosyvoice.yaml`、`campplus.onnx`、`speech_tokenizer_v1.onnx`、`spk2info.pt`、`llm.pt`、`flow.pt`、`hift.pt`，放在 Git 忽略的 `models/breezyvoice-p0b2/checkpoint/`。 |
| 推論程式 | [mtkresearch/BreezyVoice](https://github.com/mtkresearch/BreezyVoice/tree/d592c9d3e8927a0f53f68616387060dcd32a05ea) commit `d592c9d3e8927a0f53f68616387060dcd32a05ea`，獨立複本位於 `models/breezyvoice-p0b2/source/`。本機以其 `single_inference.py` 的 `CustomCosyVoice`、`single_inference` 呼叫模型，無產品整合。 |
| 授權來源 | [模型卡](https://huggingface.co/MediaTek-Research/BreezyVoice/blob/e33b502e0ac21c16b0ee0d00df66ac3fa737393d/README.md)標示 `apache-2.0`；[程式 LICENSE](https://github.com/mtkresearch/BreezyVoice/blob/d592c9d3e8927a0f53f68616387060dcd32a05ea/LICENSE)為 Apache-2.0。參考音訊使用程式倉庫附的 `data/example.wav`，其聲音權利及產品使用情境尚未獨立核准；本次僅供內部研究聽測。 |
| 平台與環境 | Mac mini Apple M4、arm64、macOS 27.2.1（26B131）、Python 3.10.22；專用 `models/breezyvoice-p0b2/.venv/`。實際已安裝套件版本見 `benchmarks/breezyvoice/requirements.lock.txt`；主要版本為 PyTorch／torchaudio 2.3.1、ONNX Runtime 1.22.1、g2pw 0.1.2、Transformers 4.44.2。 |
| 前處理限制 | 上游 Linux 專用 `ttsfrd` wheel 無法用於此機；替代 WeTextProcessing 1.0.3 的 Pynini 2.1.5 在 macOS arm64 缺少 OpenFst 標頭 `fst/util.h`。本次六句與參考逐字稿因此使用**原文保留的正規化替代**，再由上游注音與模型流程處理；六句都沒有阿拉伯數字。這與完整官方前處理不同，聽測結果須連同此限制解讀。 |

`g2pw` 模型與 BERT tokenizer 使用前次技術實測已固定的官方快照，分別複製到獨立測試目錄；g2pW 原始來源為 [YC-Chen/g2pW](https://huggingface.co/YC-Chen/g2pW/tree/fb4784f7dce8466a53dd4f3552f5a4c5b657b90c)，BERT tokenizer 來源為 [google-bert/bert-base-chinese](https://huggingface.co/google-bert/bert-base-chinese/tree/8f23c25b06e129b6c986331a13d8d025a92cf0ea)。g2pw 0.1.2 把建構參數 `num_workers=0` 視為預設值，因此聽測腳本在初始化後設 `converter.num_workers = 0`，避免 macOS DataLoader 子程序卡住。這只改前處理執行方式，沒有修改模型權重、輸入句子或音訊速度。

## 聽測音檔

輸出目錄：`outputs/breezyvoice-p0b2/accent-normal-20261208/`（Git 忽略）。共用語料來源：`tests/fixtures/tts_zh_tw_cases.json`。選取 `tw_daily`、`tw_terms`、`poly_bank`、`poly_weight`、`srt_short`、`srt_tight` 六句；各句原文、WAV 檔名、取樣率與 SHA256 見同目錄 `manifest.json`。使用官方倉庫 `data/example.wav` 作參考聲音，參考逐字稿取自其 `data/batch_files.csv`。以模型預設速度生成，沒有傳入加速參數，也沒有做音訊伸縮、裁切或後製。

`srt_short` 與 `srt_tight` 只提供短句的口音樣本；**不以長度判定字幕容納**。本輪未量測正式 RTF、記憶體或其他效能門檻；沒有進行語速比較或 SRT 時間軸驗證。產生 WAV 不代表口音合格。

## 重現指令

以下在專案根目錄執行。模型下載需網路；推論指令以本機路徑載入，設 Hugging Face 離線旗標。`outputs/` 目的目錄需為空，以免覆蓋聽測檔案。`requirements.lock.txt` 是本次實際環境的版本清單；舊版 Whisper 建置需先裝 `setuptools`，再關閉該套件的隔離建置。

```sh
git clone https://github.com/mtkresearch/BreezyVoice.git models/breezyvoice-p0b2/source
git -C models/breezyvoice-p0b2/source checkout --detach d592c9d3e8927a0f53f68616387060dcd32a05ea
UV_CACHE_DIR=/private/tmp/localtts-breezy-uv uv venv models/breezyvoice-p0b2/.venv --python 3.10
UV_CACHE_DIR=/private/tmp/localtts-breezy-uv uv pip install --python models/breezyvoice-p0b2/.venv/bin/python setuptools==80.9.0
UV_CACHE_DIR=/private/tmp/localtts-breezy-uv uv pip install --no-build-isolation-package openai-whisper --python models/breezyvoice-p0b2/.venv/bin/python -r benchmarks/breezyvoice/requirements.lock.txt
HF_HOME=models/breezyvoice-p0b2/hf-cache models/breezyvoice-p0b2/.venv/bin/python -c 'from huggingface_hub import snapshot_download; snapshot_download(repo_id="MediaTek-Research/BreezyVoice", revision="e33b502e0ac21c16b0ee0d00df66ac3fa737393d", local_dir="models/breezyvoice-p0b2/checkpoint", allow_patterns=["campplus.onnx", "cosyvoice.yaml", "flow.pt", "hift.pt", "llm.pt", "speech_tokenizer_v1.onnx", "spk2info.pt"], max_workers=2)'
cp -R models/primetts-v2.1/G2PWModel models/breezyvoice-p0b2/G2PWModel
cp -RL models/primetts-v2.1/hf/hub/models--google-bert--bert-base-chinese/snapshots/8f23c25b06e129b6c986331a13d8d025a92cf0ea models/breezyvoice-p0b2/bert-base-chinese
HF_HOME=models/breezyvoice-p0b2/hf-cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 MPLCONFIGDIR=/private/tmp/localtts-breezy-mpl XDG_CACHE_HOME=/private/tmp/localtts-breezy-cache models/breezyvoice-p0b2/.venv/bin/python scripts/generate_breezyvoice_p0b2.py --source models/breezyvoice-p0b2/source --model models/breezyvoice-p0b2/checkpoint --g2pw-model models/breezyvoice-p0b2/G2PWModel --bert-tokenizer models/breezyvoice-p0b2/bert-base-chinese --output outputs/breezyvoice-p0b2/accent-normal-20261208
```

## 驗收狀態

**PASS（聽測素材準備）**：六句均成功生成，`manifest.json` 記錄六個可讀的 22,050 Hz 單聲道 WAV、逐檔 SHA256 與來源文字。**NOT_RUN（人工口音）**：尚未取得人工 PASS／FAIL 裁決。完整效能、語速及 SRT 時間軸檢查依本輪要求 **NOT_RUN**。正式模型選型維持 NO-GO，直到另有人工口音核准及後續必要驗收。
