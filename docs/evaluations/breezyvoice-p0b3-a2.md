# P0-B3-A2：台灣華語文字正規化適配驗證

基線：`main` HEAD `bde1649b36b892db35d1c040945c218deff67392`。本輪只在 P0-B3-A1 的獨立 Conda 環境測試固定版 WeTextProcessing 1.0.3、Pynini 2.1.5；未修改上游套件、升級套件、載入 TTS 模型、生成 WAV、進入產品整合或執行 apply。逐項原始字幕、A1 官方預設輸出、本輪關閉繁轉簡的官方輸出、適配輸出及字串差異見[結果 JSON](breezyvoice-p0b3-a2-results.json)。

## 規則來源與最小原型

- `tn/chinese/data/math/operator.tsv` 將 ASCII `-` 映射為「减」。`tn/chinese/rules/math.py` 的 Math tagger 接受獨立運算符；在英文字母間的 `Wi-Fi`、`USB-C` 仍命中，固定版直接輸出 `Wi减Fi`、`USB减C`。`GPT-4` 則被讀作 `GPT负四`。這些是對固定版輸出的實測；沒有把所有連字號都視為同一條解析路徑。
- `tn/chinese/rules/cardinal.py` 的 `Cardinal.build_tagger` 明確將 `二百`、`二千`、`二万` 改寫成 `两百`、`两千`、`两万`。所以 `traditional_to_simple=False` 不會消除金額中的「两」。`tn/chinese/data/char/traditional_to_simple.tsv` 另有 `兩→两`，但在本輪明確關閉的設定下並非該金額輸出的原因。
- [驗證及最小原型腳本](../../scripts/verify_breezyvoice_p0b3_a2.py)只保護已審視的三個英文專有名詞 `Wi-Fi`、`USB-C`、`GPT-4`。正規化前以保留的私用區字元暫存完整詞，官方 TN 完成後核對每個標記恰好出現一次，再還原原詞；若原文已有私用區字元則明確拒絕。最後將官方輸出中的 `两` 轉為 `兩`。這是文字適配原型，並非產品實作。全域 `两→兩` 也會改動原文已有的簡體「两」；擴大採用前須確認輸入政策或收窄轉換範圍。

官方中文 normalizer 使用 `remove_erhua=False, full_to_half=False, traditional_to_simple=False`，其他選項維持固定版預設。FST 另放於 `models/breezyvoice-p0b3-a1/fst-cache-a2/zh-preserve/`，不與 A1 預設繁轉簡或 A1 保留繁體快取共用。固定版 `Processor.build_fst` 的檔名沒有選項鍵；腳本在同一 A2 設定下先建圖再重新初始化讀取快取，逐句比對兩次結果。A2 的 R4 官方輸出亦與 A1 隔離快取的繁體設定逐句相符。

## 回歸結果

**PASS（文字與快取一致性）**：原始 R4 16／16 句、邊界 9／9 句通過；重複初始化的官方適配輸出逐項一致。R4 僅 `mixed_brand` 與 `numbers_price` 被原型改動，其餘 14 句與本輪官方 TN 完全相同。

| 案例 | 官方 TN（關閉繁轉簡） | 適配後 |
|---|---|---|
| R4 `mixed_brand` | `請打開 iPhone 的 Wi减Fi，確認 App 已更新。` | `請打開 iPhone 的 Wi-Fi，確認 App 已更新。` |
| R4 `numbers_price` | `票價是新台幣一千两百八十元，折扣後是九百八十元。` | `票價是新台幣一千兩百八十元，折扣後是九百八十元。` |
| `USB-C` | `USB减C` | `USB-C` |
| `GPT-4` | `GPT负四` | `GPT-4` |

**PASS（避免過度保護）**：一般算式 `3-2=1`、負數 `-5`、數字區間 `3-5` 與 `3～5`、變數算式 `A-2=3`、近似但非完整詞的 `Wi-FiX USB-C2 GPT-40` 均未進入保護清單。測試確認無保護的案例沿用官方 TN 輸出（除明確的 `两→兩` 映射）；例如 `3-2=1→三减二等于一`、`-5→负五`、`3-5公里→三到五公里`。這也顯示 `-` 在數學和區間中的解讀受上下文影響，不能全面跳過。

**PARTIAL（台灣華語文字適配）**：三個列名專有詞和本次金額的字形已修正。數學規則仍輸出簡體「减」「负」「于」等；英文詞保護採明確清單，清單外的專有名詞未驗證。未檢查語音、跨平台或完整台灣慣用讀法，不能據此認定正式文字適配已通過。

**FAIL（套件一致性）**：`pip check` 退出碼 1。固定版 Pynini 2.1.5 的 metadata 宣告需要 `cython`，目前 Conda 環境未安裝。原先「失敗且無診斷輸出」是環境變數 `PIP_QUIET=1` 隱藏一般檢查訊息；移除它並關閉 pip cache 警告後，標準輸出明確為 `pynini 2.1.5 requires cython, which is not installed.`。本輪依固定版本限制未補裝或調整套件，因此此關卡仍未通過；官方 TN 可運行不等於依賴一致性通過。

## 重現

從專案根目錄執行，沿用 A1 已建立的 `models/breezyvoice-p0b3-a1/tn-py310/`。首次執行請選全新的 A2 FST 目錄與結果檔；腳本拒絕覆寫結果。這些命令只做文字處理。

```sh
models/breezyvoice-p0b3-a1/tn-py310/bin/python scripts/verify_breezyvoice_p0b3_a2.py \
  --cache-dir models/breezyvoice-p0b3-a1/fst-cache-a2-recheck/zh-preserve \
  --output models/breezyvoice-p0b3-a1/a2-results-recheck.json
env -u PIP_QUIET PIP_NO_CACHE_DIR=1 models/breezyvoice-p0b3-a1/tn-py310/bin/python -m pip check
```

人工審查關卡：先決定是否接受專有詞清單、私用區標記及全域 `两→兩` 的適配範圍，再處理缺少 `cython` 的套件一致性問題。正式產品整合與模型選型仍未核准。
