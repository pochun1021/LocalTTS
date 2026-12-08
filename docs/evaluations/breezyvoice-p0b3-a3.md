# P0-B3-A3：完整前處理與 BreezyVoice 整合驗證

基線：`main` HEAD `1f442186331ecfb9499adaa006cee162e28ec6d6`。本輪只驗證已核准的 A2 文字適配與六筆 BreezyVoice 語音；未改模型權重、原始 R4 SRT 文字或正式產品流程，也未執行完整效能測試或 apply。人工回歸聽測尚待執行。

## 環境與接線

- A1 Conda 環境補入固定 `Cython==0.29.37`，其餘既有套件未升級。`WeTextProcessing==1.0.3`、`pynini==2.1.5`、Cython 版本列於 [A3 pip 鎖定資訊](breezyvoice-p0b3-a3-pip-requirements.txt)；原 A1 環境紀錄保留。`env -u PIP_QUIET PIP_NO_CACHE_DIR=1 .../tn-py310/bin/python -m pip check` 回傳 `No broken requirements found.`
- [輸入準備腳本](../../scripts/prepare_breezyvoice_p0b3_a3.py)只讀 R4 fixture，核對 A1 所記 SHA-256 後，用官方 TN `remove_erhua=False, full_to_half=False, traditional_to_simple=False` 與原 A2 `adapt` 產出六筆 [TN 計畫](breezyvoice-p0b3-a3-tn-plan.json)。原始字幕與 TTS 衍生輸入分欄保存。A2 已審視的 `Wi-Fi`、`USB-C`、`GPT-4` 清單及私用區標記恰好一次的檢查原樣沿用；`两→兩` 僅作用於衍生語音文字。原始 R4 fixture SHA-256 為 `eb2258f295a41a5fbefbf56b36918675d78338aa40671e1f5750b0d814ca943b`，檔案未修改。
- [生成腳本](../../scripts/generate_breezyvoice_p0b2_r4.py)讀入 TN 計畫時跳過 R4 的手填 `spoken_text`，沿用上游 `text_normalize_new` 的空格及標點處理；其 TN 物件是原有 identity fallback，因此官方 TN 不會再跑一次。之後沿用 `get_bopomofo_rare` 與原有推論路徑。實際模型文字與 token ID 均保存於 [音檔 manifest](breezyvoice-p0b3-a3-audio/manifest.json)。

## 驗證結果

**PASS（依賴與文字）**：`pip check` 通過。[25 筆文字回歸結果](breezyvoice-p0b3-a3-text-regressions.json)包含 R4 16／16、邊界 9／9，重新初始化 FST 後逐筆相同；兩個新增的衍生輸入及標記完整性單元測試通過。六筆 TN 衍生文字中的日期與價格均以中文數字表示，價格的「兩」為繁體，`mixed_brand` 保留 `Wi-Fi`。

**PASS（固定輸入與聲學重現）**：使用相同 BreezyVoice 來源 revision `d592c9d3e8927a0f53f68616387060dcd32a05ea`、模型 revision `e33b502e0ac21c16b0ee0d00df66ac3fa737393d`、模型檔案雜湊、參考聲線 SHA-256 `ccc4fd149dfa0c6126f178f496193b6c8fee56f3e49af0e67950440a91164624`、原始種子及上游預設語速。六筆實際模型文字及解碼 float32 PCM SHA-256 均與[既有 R4 音檔](breezyvoice-p0b2-r4-audio/manifest.json)相同：

| 案例 | 種子 | 新／舊模型文字 | 新／舊 PCM | 音檔 |
|---|---:|---|---|---|
| tw_terms | 1986 | 相同 | 相同 | [WAV](breezyvoice-p0b3-a3-audio/tw_terms.wav) |
| daily_weather | 1988 | 相同 | 相同 | [WAV](breezyvoice-p0b3-a3-audio/daily_weather.wav) |
| daily_reply | 1989 | 相同 | 相同 | [WAV](breezyvoice-p0b3-a3-audio/daily_reply.wav) |
| mixed_brand | 1992 | 相同 | 相同 | [WAV](breezyvoice-p0b3-a3-audio/mixed_brand.wav) |
| numbers_date | 1997 | 相同 | 相同 | [WAV](breezyvoice-p0b3-a3-audio/numbers_date.wav) |
| numbers_price | 1998 | 相同 | 相同 | [WAV](breezyvoice-p0b3-a3-audio/numbers_price.wav) |

六個 WAV 的檔案 SHA-256 與 R4 不同，但每檔差異只在第 60–62 位元組的 `PEAK` 標頭欄位；長度、格式與 PCM 完全一致。不要以容器檔雜湊差異推論聲音差異。逐檔完整雜湊、取樣率、frame 數與模型輸入見 manifest。

**PARTIAL（人工驗收）**：六筆音檔已保存，尚未進行人工回歸聽測；本輪不宣稱聽感品質或產品整合驗收通過。停止於此關卡。

## 重現

從專案根目錄執行。結果腳本會拒絕覆寫現有結果；重跑時請指定新的輸出檔與音檔目錄。沿用已存在的 A2 FST cache、BreezyVoice 模型與本機環境。

```sh
env -u PIP_QUIET PIP_NO_CACHE_DIR=1 models/breezyvoice-p0b3-a1/tn-py310/bin/python -m pip check
python3 -m unittest tests/test_breezyvoice_p0b3_a3.py
models/breezyvoice-p0b3-a1/tn-py310/bin/python scripts/verify_breezyvoice_p0b3_a2.py --output docs/evaluations/breezyvoice-p0b3-a3-text-regressions-RECHECK.json --cache-dir models/breezyvoice-p0b3-a1/fst-cache-a2/zh-preserve
models/breezyvoice-p0b3-a1/tn-py310/bin/python scripts/prepare_breezyvoice_p0b3_a3.py --output docs/evaluations/breezyvoice-p0b3-a3-tn-plan-RECHECK.json --cache-dir models/breezyvoice-p0b3-a1/fst-cache-a2/zh-preserve
HF_HOME=models/breezyvoice-p0b2/hf-cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUTF8=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/private/tmp/localtts-breezy-mpl XDG_CACHE_HOME=/private/tmp/localtts-breezy-cache models/breezyvoice-p0b2/.venv/bin/python scripts/generate_breezyvoice_p0b2_r4.py --source models/breezyvoice-p0b2/source --model models/breezyvoice-p0b2/checkpoint --g2pw-model models/breezyvoice-p0b2/G2PWModel --bert-tokenizer models/breezyvoice-p0b2/bert-base-chinese --tn-plan docs/evaluations/breezyvoice-p0b3-a3-tn-plan-RECHECK.json --output docs/evaluations/breezyvoice-p0b3-a3-audio-RECHECK
```
