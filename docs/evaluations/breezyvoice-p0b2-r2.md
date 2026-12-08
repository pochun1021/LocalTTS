# P0-B2-R2：BreezyVoice 多音字注音 A/B 盲聽對照

基線：本機 `main` HEAD `a234d681aa213e264b2b4bd1c99cffebc4b895a4`。範圍僅含共用語料的 `poly_bank`、`poly_weight`，每句 A/B 各三次。此輪只準備受控聽測素材，**不自行判定語音品質或正式模型選型**。OpenFst／文字正規化替代、參考聲線、模型權重與產品規格均維持 P0-B2 第一輪設定。

## 對照設計與實際文字輸入

| 案例 | A：既有模型文字輸入 | B：在正規化後明示讀音的模型文字輸入 |
|---|---|---|
| `poly_bank` | 我明天要去銀行辦事，順道走過行人穿越道。 | 我明天要去銀行`[:ㄏㄤ2]`辦事，順道走過行`[:ㄒㄧㄥ2]`人穿越道。 |
| `poly_weight` | 這個問題很重要，請重新確認資料。 | 這個問題很重`[:ㄓㄨㄥ4]`要，請重`[:ㄔㄨㄥ2]`新確認資料。 |

表中的反引號只供閱讀，實際字串不含反引號。B 使用[上游 `字[:注音]` 格式](https://github.com/mtkresearch/BreezyVoice/blob/d592c9d3e8927a0f53f68616387060dcd32a05ea/README.md)。本機仍採原文保留正規化：若把標記放在正規化**之前**，固定版 `text_normalize_new` 會刪掉標記前的「行／重」，唯讀預檢已重現。測試腳本因此先對 A/B 執行同一正規化，再只替 B 插入上述標記，兩組均經 `get_bopomofo_rare`；唯讀預檢及實際 `run_manifest.json` 均確認 B 標記在此步驟保留。A/B 的模型文字 token 數分別為 `poly_bank` 25／43、`poly_weight` 15／36；完整 token IDs 記於 manifest。這是本輪測試輸入的最小差異，未改上游程式、模型或原有 WAV。

| 固定項目 | 本輪設定 |
|---|---|
| 權重／原始碼 | Hugging Face `MediaTek-Research/BreezyVoice` commit `e33b502e0ac21c16b0ee0d00df66ac3fa737393d`；上游原始碼 commit `d592c9d3e8927a0f53f68616387060dcd32a05ea`。模型資產逐檔 SHA256 寫入本輪 `run_manifest.json`。 |
| 參考聲線 | 同一個上游 `data/example.wav`，SHA256 `ccc4fd149dfa0c6126f178f496193b6c8fee56f3e49af0e67950440a91164624`；逐字稿與 P0-B2 第一輪相同。 |
| 推論流程 | 同一 macOS 獨立環境、原文保留正規化、g2pw、零樣本推論、CPU、模型預設語速與 22,050 Hz WAV 輸出；不做後製。 |
| 亂數控制 | 三次使用固定種子表 `1986`、`1987`、`1988`；每個重複次序的 A/B 在推論前重設 Python、NumPy、PyTorch 為**同一種子**。不同種子用於觀察抽樣變異；YAML 載入時原有種子 1986 不變。 |

## 輸出與盲聽規則

Git 忽略目錄 `outputs/breezyvoice-p0b2/r2-polyphone-ab-20261208/` 包含：

| 路徑 | 用途 |
|---|---|
| `raw/` | 12 個未後製 WAV，檔名標示案例、組別與重複次序，供內部重現核對。 |
| `run_manifest.json` | 正規化後與實際模型文字、文字 token IDs、固定參數、來源與音檔雜湊。含組別，**盲聽前勿開啟**。 |
| `blind/`、`blind/manifest.json` | 12 個隨機檔名的相同位元組 WAV；manifest 僅列匿名檔名、案例原文與 SHA256，沒有 A/B、種子或重複次序。人工聽測只使用此目錄。 |
| `answer_key.json` | 匿名檔案與 A/B／種子的對應表；待盲聽評分記錄後再開啟。 |

請對每個匿名片段記錄讀音、台灣華語口音與自然度，並比較同一句的六個片段是否穩定；在評分完成前不查看 `raw/`、`run_manifest.json` 或 `answer_key.json`。音檔存在與雜湊不同僅是技術觀察，不代表發音優劣。

## 重現

從專案根目錄執行，先依[P0-B2 原始紀錄](breezyvoice-p0b2.md)備妥同一模型、參考音訊、g2pw／BERT 資產與獨立虛擬環境。輸出目的地必須不存在或為空，避免覆蓋既有盲聽樣本。

```sh
HF_HOME=models/breezyvoice-p0b2/hf-cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUTF8=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/private/tmp/localtts-breezy-mpl XDG_CACHE_HOME=/private/tmp/localtts-breezy-cache models/breezyvoice-p0b2/.venv/bin/python scripts/generate_breezyvoice_p0b2_r2.py --source models/breezyvoice-p0b2/source --model models/breezyvoice-p0b2/checkpoint --g2pw-model models/breezyvoice-p0b2/G2PWModel --bert-tokenizer models/breezyvoice-p0b2/bert-base-chinese --output outputs/breezyvoice-p0b2/r2-polyphone-ab-20261208
```

## 驗收狀態

**PASS（素材與控制條件）**：`poly_bank`、`poly_weight` 的 A/B 各 3／3 生成成功，共 12 個原始 WAV 和 12 個匿名副本；逐檔 SHA256 完全對應，均為 22,050 Hz 單聲道。七個模型資產的 Hugging Face 本機 metadata 均指向指定 commit，逐檔雜湊已保存。四個「案例 × 組別」各有三個不同 WAV 雜湊，表示固定的三個不同種子產生了不同位元輸出；**不能由此判斷讀音或聽感穩定性**。盲聽 manifest 不含 A/B、種子或重複次序。

**NOT_RUN（人工品質與發音穩定性）**：等待人工盲聽後才解盲與判讀，不自行判定 A/B 優劣或正式模型合格。完整效能、語速、SRT 時間軸與產品整合均 **NOT_RUN**。開始本輪時核對 `origin/main...HEAD` 為遠端獨有 0、在地獨有 2 個既有審查提交；本輪沒有建立分支。
