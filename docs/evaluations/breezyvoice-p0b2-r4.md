# P0-B2-R4：一般字幕語音品質人工聽測包

基線：`main` HEAD `c6b232b87a8bddcc63386a0b9d3e964a941d06e6`。本輪以既有 BreezyVoice 模型、參考聲線及離線推論環境製作一般繁體中文字幕聽測樣本。R3 固定種子 PCM 重現性已核准；R4 不重新驗證 R3，也不以生成結果挑選種子。

## 固定測試設計

- [16 句語料](../../tests/fixtures/breezyvoice_p0b2_r4.json)在推論前固定，涵蓋既有 `tw_terms`、日常對話、知識解說、中英混讀、多音字、數字、日期、極短句及長句。
- 種子依語料順序預先指定為 1986 至 2001，每句各一個種子、只生成一次。沒有重抽、篩選或排除音檔。
- 使用 R2/R3 的 `CustomCosyVoice`、相同參考音訊與文字、保留原文的正規化替代路徑、g2pw `get_bopomofo_rare` 預設注音，以及 `inference_zero_shot_no_normalize`。不全面強制注音，不指定速度，也不做音訊後處理。
- 原字幕含阿拉伯數字的兩句，在語料檔預先明列中文口語 `spoken_text`，以避開既有 macOS 身分正規化替代路徑無法處理數字的限制。其餘句子以原文進入既有流程。模型實際收到的文字、token IDs、原文、種子及參考文字均記於[音檔 manifest](breezyvoice-p0b2-r4-audio/manifest.json)。

## 交付與量測

[16 個 WAV 音檔](breezyvoice-p0b2-r4-audio/)與 manifest 一同提交，可依 manifest 順序逐句聽測。音檔全為 22,050 Hz、單聲道、32 位元浮點 WAV，總長 95.167 秒。manifest 保存逐檔 WAV SHA256、PCM SHA256、取樣數、長度、取樣率及格式；PCM SHA256 是 SoundFile 以 `float32`、二維單聲道解碼後，對 C 順序樣本位元組計算。生成前即寫入完整送模文字與種子計畫，每完成一檔立即更新量測紀錄。

| 類別 | 音檔 | 句數 |
|---|---|---:|
| 台灣用語、日常對話 | `tw_terms`、`tw_daily`、`daily_weather`、`daily_reply` | 4 |
| 知識解說 | `knowledge_encryption`、`knowledge_earthquake` | 2 |
| 中英混讀 | `mixed_brand`、`mixed_abbrev` | 2 |
| 多音字 | `poly_bank`、`poly_weight`、`poly_music` | 3 |
| 數字、日期 | `numbers_date`、`numbers_price` | 2 |
| 短句、長句 | `srt_short`、`srt_tight`、`long_explanation` | 3 |

**PASS（聽測包完整性）**：16／16 預定案例有且只有一個 WAV；獨立重新解碼及計算後，16／16 的 WAV 與 PCM SHA256 均符合 manifest，且取樣率、聲道、取樣數有效。這個 PASS 僅證明檔案與紀錄完整，**不代表語音品質 PASS**。

**PASS（階段性人工語音品質驗收；使用者裁決）**：符合 14／16（87.5%）、普通 2／16（12.5%）、不符合 0／16。整體口音大致符合台灣華語，偶爾異常；自然度為「自然」。`daily_reply` 的部分語句近似非華語母語者發音，`daily_weather` 的機械感較重；兩者已保存為[回歸聽測案例](../../tests/fixtures/breezyvoice_p0b2_quality_regressions.json)。使用者沒有提供這兩句各自的「符合／普通」等級，因此不推定個別分數。

**選型裁決**：BreezyVoice 列為優先整合模型，正式選型尚未核准；局部語音品質研究至此結束。已觀察到既有正規化會移除混讀句的英文周圍空白；`knowledge_earthquake` 的預設 g2pw 會在「晃」加上注音。兩者的實際送模文字都已在 manifest 保存。

OpenFst、參考聲線更換、完整效能測試、SRT 時間軸實作及 apply 均 **NOT_RUN**。特別是 `srt_tight` 音檔長度 5.140 秒，本輪不據既有 2 秒字幕長度做時間軸或配速裁決。

## 重現方式

在相同本機模型資產與環境、指定基線為 HEAD 的祖先，且輸出目錄不存在或為空時執行。生成腳本會拒絕覆寫非空目錄；重跑請指定新的輸出目錄。

```sh
HF_HOME=models/breezyvoice-p0b2/hf-cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUTF8=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/private/tmp/localtts-breezy-mpl XDG_CACHE_HOME=/private/tmp/localtts-breezy-cache models/breezyvoice-p0b2/.venv/bin/python scripts/generate_breezyvoice_p0b2_r4.py --source models/breezyvoice-p0b2/source --model models/breezyvoice-p0b2/checkpoint --g2pw-model models/breezyvoice-p0b2/G2PWModel --bert-tokenizer models/breezyvoice-p0b2/bert-base-chinese --output docs/evaluations/breezyvoice-p0b2-r4-audio
```
