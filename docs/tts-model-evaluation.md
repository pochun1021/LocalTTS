# LocalTTS P0-A：台灣華語本機 TTS 模型來源篩選

來源初查日期：2026-12-07；人工裁決更新：2026-12-08（Asia/Taipei）。下方來源篩選表保留初查時的模型卡證據；後續 PrimeTTS v2.1 與 BreezyVoice 的人工聽測分別見各自實測報告。來源聲明不等於本專案的實測結果，也不等於台灣華語口音品質核准。

**目前選型結論：無合格預設模型。** PrimeTTS v2.1 人工總評「仍有很重的大陸口音」，台灣華語口音驗收 **FAIL**，正式模型選型 **NO-GO**；與其使用相同權重的 PrismVoice-TW 一併排除。PrimeTTS v1 暫緩。既有 PrimeTTS 技術實測結果保留。BreezyVoice 六句初步口音篩選 **CONDITIONAL PASS**：整體為自然台灣口音、自然度普通且明顯優於 PrimeTTS，但 `tw_terms`、`poly_bank` 不符合，`poly_weight` 亦有非母語感；保留主要候選資格，正式語音品質與模型選型尚未核准。P0-B2-R2 兩句多音字 A/B 各三次的人工盲聽與解盲已完成：明示注音的 B 組發音六檔均為 5 分、發音均分較 A 高 0.50；口音與自然度均分各低約 0.17，沒有全面改善證據。裁決保留注音控制能力，不採用全面強制注音。[R3 固定種子重現性](evaluations/breezyvoice-p0b2-r3.md)在指定兩句、兩個種子與 A/B 配置下，16／16 次新生成的 PCM 與 R2 原檔一致；此結果不改變品質裁決。本輪未做完整效能、語速或 SRT 時間軸驗證。

## 必要篩選規則

模型須有可核對的**台灣華語聲學口音／聲線**支援證據，才可進入候選。僅支援繁體字輸入、台灣用詞或台灣字音，均不能證明輸出聲學口音是台灣華語；一般「Chinese／Mandarin」也不足。能以台灣參考音訊克隆聲音，不自動證明模型提供台灣華語聲線。缺乏明確證據者保留排除理由與來源，**不下載、安裝或實測**。效能、知名度、跨平台能力及候選數量均不能覆蓋此門檻；候選數量不設下限，零候選也須如實記錄。

通過來源篩選只是取得後續驗證資格。台灣華語發音、韻律與自然度仍須由熟悉台灣華語者按核准的評分方式人工聽測；授權、效能、離線與平台支援另行查核。未通過人工核准前，不設定預設模型或宣稱產品支援。

## 來源初查通過者與後續狀態

| 模型及來源快照 | 可核對的台灣華語口音證據 | 本輪判讀與待查事項 |
|---|---|---|
| [Luigi/PrimeTTS](https://huggingface.co/Luigi/PrimeTTS/blob/7c47a46121d7006b2fc3cf7c49349fe5a86a9c5d/README.md) · `7c47a46121d7006b2fc3cf7c49349fe5a86a9c5d` | 模型卡直接稱「Taiwan-Mandarin」，v2.1 列三個 Taiwan-Mandarin 聲線，v1 列一個 zh-TW 聲線；有本機 ONNX／CPU 使用範例。 | **v2.1：人工口音 FAIL，正式選型 NO-GO，已排除。** 技術量測保留於實測報告。**v1：暫緩**，不能把 v2.1 的聽測結果直接推定為 v1 結果。 |
| [MediaTek-Research/BreezyVoice](https://huggingface.co/MediaTek-Research/BreezyVoice/blob/e33b502e0ac21c16b0ee0d00df66ac3fa737393d/README.md) · `e33b502e0ac21c16b0ee0d00df66ac3fa737393d` | 模型卡明稱為「specifically adapted for Taiwanese Mandarin」的聲音克隆 TTS，並描述注音輔助與中英切換。文件提供指定本機模型路徑的用法。 | **初步口音 CONDITIONAL PASS，保留主要候選**；正式品質與選型未核准。六句人工結果及 R1 排查見[實測紀錄](evaluations/breezyvoice-p0b2.md)；[R2 解盲報告](evaluations/breezyvoice-p0b2-r2.md)顯示明示注音在兩句的發音評分局部改善，但口音／自然度未同步改善；[R3 報告](evaluations/breezyvoice-p0b2-r3.md)確認指定固定種子的 PCM 重現性。模型卡標示 Apache-2.0；參考音訊及整體使用權利仍須確認。 |
| [PrismLive/PrismVoice-TW](https://huggingface.co/PrismLive/PrismVoice-TW/blob/f2ce751a6bd50794c7df4c29d3a49cec4b781b9c/README.md) · `f2ce751a6bd50794c7df4c29d3a49cec4b781b9c` | 模型卡明稱「Taiwan Mandarin voice」，列出三個台灣華語聲線及 ONNX 輸入。 | **排除**：模型卡明示 ONNX 權重是未修改的 PrimeTTS v2.1；該權重已因人工口音 FAIL 判定 NO-GO。不另將封裝或前處理差異視為獨立通過口音的模型。 |

表中的模型卡描述是**來源聲明**；兩個實測版本的人工裁決與技術資料以各自報告為準。官方在其他硬體上的 RTF 或示例不能推導本專案平台支援或最低硬體需求。

## 排除及相近模型

| 模型／系列及來源 | 排除原因 |
|---|---|
| [Luigi/matcha-zh-tw-en-8k](https://huggingface.co/Luigi/matcha-zh-tw-en-8k/blob/1236f7e65e66999bf36063076fc94ff9a2a0e2cb/README.md) 及其 [GGUF 轉換](https://huggingface.co/Luigi/matcha-zh-tw-en-8k-gguf/blob/33f06aa142b003b67a090af975558cb39e181953/README.md) | 模型卡明說**只有詞典改成台灣讀音**，聲學口音／捲舌與韻律仍是原本的中國普通話；GGUF 是同一聲學模型的格式轉換。因此未通過必要口音條件。 |
| [Phoonnx/vits-zh_tw-yt_female-espeak](https://huggingface.co/Phoonnx/vits-zh_tw-yt_female-espeak/blob/36a480bee5b4c2c717065cb4cdc0f31a5879ace0/README.md) | 模型卡列 `zh-TW` 語言與 espeak 前處理，但未明示台灣華語**聲學口音**；語言標籤不足以通過。若日後取得明確聲線證據，可重新審查。 |
| [MeloTTS Chinese](https://huggingface.co/myshell-ai/MeloTTS-Chinese/blob/af5d207a364ea4208c6f589c89f57f88414bdd16/README.md) | 官方僅聲明 Chinese／中英混讀，沒有台灣華語聲學口音證據。先前曾因 CPU 效能列為煙霧測試優先項；依新必要條件**撤回該建議**。未下載、安裝或實測。 |
| [Qwen3-TTS 0.6B CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice/blob/85e237c12c027371202489a0ec509ded67b5e4b5/README.md) | 模型卡列中文固定聲線，但未明示其聲學口音為台灣華語；中文聲線不足以通過。 |
| [CosyVoice2 0.5B](https://huggingface.co/FunAudioLLM/CosyVoice2-0.5B/blob/eec1ae6c79877dbd9379285cf8789c9e0879293d/README.md) | 中文零樣本或參考聲音能力，不等於內建且可核對的台灣華語口音支援；目前未找到此版本明確證據。BreezyVoice 是另行調適的模型，不能將其證據回推給 CosyVoice2。 |
| [F5-TTS v1 Base](https://huggingface.co/SWivid/F5-TTS/blob/84e5a410d9cead4de2f847e7c9369a6440bdfaca/README.md) | 未見此權重的台灣華語聲學口音聲明；參考音訊流程不足以證明。模型卡另標示權重 CC-BY-NC-4.0，授權也需另查。 |

## 搜尋範圍與後續關卡

2026-12-07 查核 Hugging Face 上指定的三個模型卡，並以模型搜尋 API 的 `zh-TW`、`zh_tw`、`Taiwan`、`Taiwanese`、`Mandarin` 等詞與 text-to-speech 篩選查找相近模型，再核對上表模型卡。搜尋不是 Hugging Face 全站或所有模型權重的完備證明；未找到明確口音證據時標示排除，不推論模型實際一定沒有該口音。此次額外辨識的 Matcha 變體是明確反例；Phoonnx 項目因證據不足排除。PrismVoice-TW 與 PrimeTTS v2.1 共享權重，不能用倉庫數量替代獨立模型數量。

P0-B2 已完成六句人工口音初篩；R1 確認兩句多音字的 g2pw 語境讀音未被明示送入模型；R2 固定條件的注音 A/B 人工盲聽已解盲。六組同種子配對的 B 組發音改善 2、持平 4、退步 0；口音改善 0、持平 5、退步 1；自然度改善 2、持平 2、退步 2。這只支持指定句子中明確注音對發音評分的局部改善，不能歸因特定音節，也不能推廣至全部字幕。正式品質未核准前，不啟動效能、語速、離線、平台與字幕時間軸關卡。授權使用情境、效能與語音起點容許值仍須人工核准。若沒有通過全部必要關卡的模型，結論保持「無合格預設模型」；不為湊候選數量而放寬口音要求。
