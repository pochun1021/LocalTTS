# P0-B2-R3：BreezyVoice 固定種子生成重現性

基線為 `main` HEAD `a9c79e1ce57b67e245fc86531019064b2d06e873`。本輪只驗證 [R2](breezyvoice-p0b2-r2.md) 的 `poly_bank`、`poly_weight`，沿用 A（未明示注音）／B（明示注音）文字配置，選種子 1986、1988；每個「案例 × 組別 × 種子」新增生成兩次，共 16 個 WAV，逐次與對應的 8 個 R2 原始 WAV 比較。未更換模型、參考聲音、推論參數、環境或文字輸入，亦未進行聽測評分。

## 控制與量測

使用 [R3 驗證腳本](../../scripts/verify_breezyvoice_p0b2_r3.py)，沿用 R2 的 `CustomCosyVoice`、原文保留正規化、g2pw 與 `inference_zero_shot_no_normalize` 路徑；每次推論前都將 Python、NumPy、PyTorch 重設為指定種子，輸出 22,050 Hz 單聲道、32 位元浮點 WAV。腳本在生成前核對指定基線是目前 HEAD 的祖先、R2 生成程式及語料未改、上游原始碼 commit、七個模型檔雜湊、參考音訊、R2 原檔雜湊，以及參考文字與各 A/B 模型文字的 token IDs。執行環境記錄於[逐次量測 JSON](breezyvoice-p0b2-r3-results.json)：PyTorch 2.3.1、NumPy 1.26.4、SoundFile 0.12.1。

PCM 雜湊定義為用 SoundFile 解碼 WAV 成 `float32`、維持二維單聲道陣列後，按 C 順序對樣本位元組計算 SHA256。波形差異在共同取樣範圍計算最大絕對差與 RMS 差；另比較取樣數、`取樣數／22050` 的長度、完整 WAV SHA256 及不同位元組位置。R3 WAV 保留在 Git 忽略的 `outputs/breezyvoice-p0b2/r3-seed-repro-20261208/`，R2 原檔沒有覆寫。

## 結果

| 案例 | 組別 | 種子 | R2 與兩次 R3 取樣數 | 音訊長度（秒） | 兩次 PCM 比對 |
|---|---|---:|---:|---:|---|
| `poly_bank` | A | 1986 | 99,840 | 4.527891 | 均相同 |
| `poly_bank` | B | 1986 | 90,880 | 4.121542 | 均相同 |
| `poly_bank` | A | 1988 | 114,688 | 5.201270 | 均相同 |
| `poly_bank` | B | 1988 | 125,696 | 5.700499 | 均相同 |
| `poly_weight` | A | 1986 | 79,104 | 3.587483 | 均相同 |
| `poly_weight` | B | 1986 | 93,184 | 4.226032 | 均相同 |
| `poly_weight` | A | 1988 | 104,960 | 4.760091 | 均相同 |
| `poly_weight` | B | 1988 | 124,928 | 5.665669 | 均相同 |

**PASS（指定條件下的 PCM 重現性）**：16／16 次新生成與各自 R2 原檔的 PCM SHA256 相同；取樣率均為 22,050 Hz，取樣數差與長度差均為 0，共同範圍最大絕對波形差與 RMS 差均為 0。R3 同一配置的兩次輸出因此也彼此相同。

**完整 WAV 檔案雜湊 0／16 相同**，但 16 組檔案大小皆相同，逐位元組比較顯示差異只在 WAV `PEAK` chunk 的時間戳欄位（偏移 60、61）；音訊資料與其餘位元組一致。這是封裝 metadata 隨寫檔時間改變，並非本輪觀察到生成波形不確定性；逐次雜湊與差異位置均保存於 JSON。

結論僅適用於此模型快照、此執行環境、兩句、A/B 配置與兩個種子。R2 不同種子間曾有聽感分數差異；本輪證實選定種子的波形可重現，**不能由此證明其他種子、平台或所有字幕均可重現，也不改變 R2 人工品質與正式選型裁決**。OpenFst、聲線更換、效能與產品 apply 均 **NOT_RUN**；正式模型選型仍待人工審查。

## 重現指令

在專案根目錄、指定基線為目前 HEAD 的祖先、R2 生成程式與語料未變，且相同本機模型資產與原始 R2 輸出存在時執行。輸出目錄需不存在或為空，報告檔需不存在，避免覆寫既有結果；若需重跑，請使用新的輸出與報告路徑。

```sh
HF_HOME=models/breezyvoice-p0b2/hf-cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUTF8=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/private/tmp/localtts-breezy-mpl XDG_CACHE_HOME=/private/tmp/localtts-breezy-cache models/breezyvoice-p0b2/.venv/bin/python scripts/verify_breezyvoice_p0b2_r3.py --source models/breezyvoice-p0b2/source --model models/breezyvoice-p0b2/checkpoint --g2pw-model models/breezyvoice-p0b2/G2PWModel --bert-tokenizer models/breezyvoice-p0b2/bert-base-chinese --r2 outputs/breezyvoice-p0b2/r2-polyphone-ab-20261208 --output outputs/breezyvoice-p0b2/r3-seed-repro-20261208 --report docs/evaluations/breezyvoice-p0b2-r3-results.json
```
