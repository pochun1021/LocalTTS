# P0-B2：BreezyVoice 台灣華語口音聽測準備

日期：2026-12-08（Asia/Taipei）。第一輪建立獨立本機推論環境，從共用語料產生正常語速 WAV。人工聽測後的**初步口音篩選為 CONDITIONAL PASS**，保留候選資格。後續 [R4 階段性人工品質驗收](breezyvoice-p0b2-r4.md)為符合 14／16、普通 2／16、不符合 0／16；BreezyVoice 現列為優先整合模型，**正式選型尚未核准**，局部語音品質研究已結束。完整前處理與跨平台相依性另見 [P0-B3-A 排查](breezyvoice-p0b3-a.md)。P0-B2-R1 只讀取既有證據排查，不安裝相依、不重生音檔、不修改推論程式，也不進行效能、語速或 SRT 時間軸驗證。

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

**PASS（聽測素材準備）**：六句均成功生成，`manifest.json` 記錄六個可讀的 22,050 Hz 單聲道 WAV、逐檔 SHA256 與來源文字。**CONDITIONAL PASS（初步口音篩選）**：人工判定整體為自然台灣口音，明顯優於 PrimeTTS，但三句仍有問題；正式語音品質與模型選型**未核准**。完整效能、語速及 SRT 時間軸檢查依本輪要求 **NOT_RUN**。

## P0-B2-R1：人工聽測與唯讀排查

### 人工裁決與逐句輸入

2026-12-08 使用者提供第一輪聽測：整體口音「自然台灣口音」、自然度「普通」，明顯優於 PrimeTTS；`poly_bank`、`poly_weight` 聽感近似非華語母語者發音。裁決為**初步口音篩選 CONDITIONAL PASS**，保留 BreezyVoice 候選資格；正式語音品質與模型選型尚未核准。逐句結果如下。

| 案例 | 共用語料原文 | 人工口音 | 本輪原文保留正規化後／注音標記後的實際文字輸入 | Whisper 文字 token 數 |
|---|---|---|---|---:|
| `tw_daily` | 等一下搭捷運到台北車站，再去超商領包裹。 | 普通 | 兩階段均與原文相同 | 24 |
| `tw_terms` | 這杯珍珠奶茶半糖去冰，總共八十五元。 | 不符合 | 兩階段均與原文相同 | 23 |
| `poly_bank` | 我明天要去銀行辦事，順道走過行人穿越道。 | 不符合 | 兩階段均與原文相同 | 25 |
| `poly_weight` | 這個問題很重要，請重新確認資料。 | 普通；有非母語感 | 兩階段均與原文相同 | 15 |
| `srt_short` | 請稍等。 | 符合 | 兩階段均與原文相同 | 5 |
| `srt_tight` | 下一站是台北車站，請準備下車。 | 符合 | 兩階段均與原文相同 | 15 |

表中的文字輸入由第一輪生成程序印出的 `Content to be synthesized`／`Synthesizing` 核對；本輪再用相同固定 g2pw、BERT tokenizer、正規化替代及原始碼**只重播文字與注音處理**，沒有呼叫語音模型。固定模型設定使用 `whisper.tokenizer.get_tokenizer(multilingual=True, num_languages=100, language='en', task='transcribe')` 與 `allowed_special='all'`，所以表中 token 數是可重建值，第一輪 manifest 未另存 token tensor。模型收到的是這些文字編碼後的 `text`／`text_len`，以及同一段參考文字、參考音訊提取出的 token／特徵／說話者 embedding；不能把表中拼寫等同於模型內部聲學判斷。

### 已證實的前處理落差

唯讀重播顯示 g2pw 在兩個多音字案例有作出語境判讀：`poly_bank` 的「銀行」為 `行=ㄏㄤ2`、「行人」為 `行=ㄒㄧㄥ2`；`poly_weight` 的「重要」為 `重=ㄓㄨㄥ4`、「重新」為 `重=ㄔㄨㄥ2`。但[固定版標記函式](https://github.com/mtkresearch/BreezyVoice/blob/d592c9d3e8927a0f53f68616387060dcd32a05ea/single_inference.py)僅替字頻小於 500 的字，或字頻小於 10,000／列入例外集合且讀音不是首選的多音字加 `[:注音]`。資料中的 `行` 字頻為 156,957、`重` 為 162,818，例外集合只有 `長`；所以前述正確的語境讀音**沒有傳給模型作明示控制**。`tw_terms` 也沒有輸出注音標記，但本輪未找到與其不符合評語直接對應的多音字門檻問題。

這是已確認的**模型輸入資訊缺失**，尚非音檔失真的已證實根因：模型仍可能自行從上下文讀對字音。`tw_daily` 與 `srt_tight` 的「一」同樣預測為 `ㄧ2` 而未明示，兩句的人工評語卻較好，顯示「沒有標記」本身不足以預測不符合。人工評語未指出具體錯字、音節或時間位置，因此無法區分讀音錯誤、聲調／連音、韻律或參考聲線影響。`poly_weight` 的「個」在 g2pw 重播為輕聲 `ㄍㄜ5`，也因高字頻未明示；是否與聽感相關同樣未知。

### OpenFst、參考聲線與推論參數

上游在沒有 Linux 專用 `ttsfrd` 時，會使用 WeTextProcessing 的中文／英文正規化；其 [官方說明](https://github.com/wenet-e2e/WeTextProcessing/blob/master/README.md)指出這套規則依賴 Pynini／OpenFst，處理數字、日期、時間、幣別、單位等書寫形式。本機缺少 `fst/util.h`，故本輪腳本在 WeTextProcessing 入口使用原文保留替代。其後 `text_normalize_new` 仍做空白、標點及括號處理；對六句重播結果都與原文相同。**已證實**六句沒有經 WeTextProcessing 規則；**未證實**官方正規化若可執行會如何改寫這六句，尤其 `tw_terms` 的中文數詞「八十五」。缺 OpenFst 不會跳過已執行的 g2pw 注音推測，也不改變已下載的模型權重或音訊生成參數。

參考聲音固定為上游 `data/example.wav`，SHA256 `ccc4fd149dfa0c6126f178f496193b6c8fee56f3e49af0e67950440a91164624`；檔案為 16 kHz、單聲道、16 位元 PCM、17.175 秒。上游 `data/batch_files.csv` 只標為「女」，腳本使用與 CSV 完全一致的參考逐字稿；六句共用同一參考聲音與文字，沒有設定 `speaker_id` 或更換聲線。走 `inference_zero_shot_no_normalize` 路徑，無速度參數或後製；`torch.cuda.is_available()` 為 false，模型走 CPU，原始碼設 `torch.set_num_threads(1)`、LLM `beam_size=1`、`sampling=25`、文字 token 比率 3–30，模型 YAML 設亂數種子 1986。**未查核**參考音訊說話者的母語口音、聲音權利或不同聲線對這三句的影響。

### 判讀與最小修正建議（未執行）

- **已證實**：六句輸入正規化與注音標記後均為原文；`行`／`重` 的 g2pw 語境讀音正確卻被字頻規則擋下；參考聲線與推論參數在六句間一致。
- **可能原因**：未明示多音字讀音可能讓模型自行判錯或韻律不穩；原文保留正規化可能影響特定詞句；固定參考聲線或模型本身也可能造成非母語感。`tw_terms` 尚無已證實的字音處理錯誤。
- **缺少證據**：三句中究竟哪個詞／音節出問題的人工標記、完整 WeTextProcessing 對同句的輸出，以及保持其他條件相同的注音明示／參考聲線對照。

若人工審查同意下一輪對照，先只對 `poly_bank` 的「銀行／行人」與 `poly_weight` 的「重要／重新」在**測試輸入**加入已確認的 `[:注音]`，保持權重、參考聲音與預設語速不變，再讓聽測者比較原檔與對照檔。這比全面放寬字頻門檻更能定位原因。對 `tw_terms` 先請聽測者標出不符合的詞或時間點，再比對完整正規化輸出；目前證據不足以提出該句的程式修正。所有對照生成、相依安裝與程式調整均未在 P0-B2-R1 執行。

上述多音字對照後續已獲核准並完成素材生成、人工盲聽及解盲；控制條件、原始評分、逐檔對應與配對結果見[P0-B2-R2 報告](breezyvoice-p0b2-r2.md)。R1 的唯讀排查結論保留，R2 結果只支持指定兩句的局部發音評分改善，尚未核准正式模型選型。
