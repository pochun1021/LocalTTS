# LocalTTS P0-A：台灣華語本機 TTS 模型來源篩選

查核日期：2026-12-07（Asia/Taipei）。本輪只查公開 Hugging Face 模型卡與模型清單；**未下載權重、安裝依賴、執行推論或聽測**。來源聲明不等於本專案的實測結果，也不等於台灣華語口音品質核准。

## 必要篩選規則

模型須有可核對的**台灣華語聲學口音／聲線**支援證據，才可進入候選。僅支援繁體字輸入、台灣用詞或台灣字音，均不能證明輸出聲學口音是台灣華語；一般「Chinese／Mandarin」也不足。能以台灣參考音訊克隆聲音，不自動證明模型提供台灣華語聲線。缺乏明確證據者保留排除理由與來源，**不下載、安裝或實測**。效能、知名度、跨平台能力及候選數量均不能覆蓋此門檻；候選數量不設下限，零候選也須如實記錄。

通過來源篩選只是取得後續驗證資格。台灣華語發音、韻律與自然度仍須由熟悉台灣華語者按核准的評分方式人工聽測；授權、效能、離線與平台支援另行查核。未通過人工核准前，不設定預設模型或宣稱產品支援。

## 通過口音來源篩選，尚未實測

| 模型及來源快照 | 可核對的台灣華語口音證據 | 本輪判讀與待查事項 |
|---|---|---|
| [Luigi/PrimeTTS](https://huggingface.co/Luigi/PrimeTTS/blob/7c47a46121d7006b2fc3cf7c49349fe5a86a9c5d/README.md) · `7c47a46121d7006b2fc3cf7c49349fe5a86a9c5d` | 模型卡直接稱「Taiwan-Mandarin」，v2.1 列三個 Taiwan-Mandarin 聲線，v1 列一個 zh-TW 聲線；有本機 ONNX／CPU 使用範例。 | **符合來源門檻**；v1、v2.1 是同一倉庫的不同版本，不把模型卡的 CER／RTF 當本專案實測。模型卡標示 Apache-2.0；各聲線來源、授權適用情境、Mac mini M4 效能與口音品質仍待核准。 |
| [MediaTek-Research/BreezyVoice](https://huggingface.co/MediaTek-Research/BreezyVoice/blob/e33b502e0ac21c16b0ee0d00df66ac3fa737393d/README.md) · `e33b502e0ac21c16b0ee0d00df66ac3fa737393d` | 模型卡明稱為「specifically adapted for Taiwanese Mandarin」的聲音克隆 TTS，並描述注音輔助與中英切換。文件提供指定本機模型路徑的用法。 | **符合來源門檻**；需釐清生成時所需參考聲音、其權利與實際輸出口音。模型卡標示 Apache-2.0；安裝相依、資產大小、CPU／M4 效能及離線行為未實測。 |
| [PrismLive/PrismVoice-TW](https://huggingface.co/PrismLive/PrismVoice-TW/blob/f2ce751a6bd50794c7df4c29d3a49cec4b781b9c/README.md) · `f2ce751a6bd50794c7df4c29d3a49cec4b781b9c` | 模型卡明稱「Taiwan Mandarin voice」，列出三個台灣華語聲線及 ONNX 輸入。 | **符合來源門檻，但非獨立聲學候選**：模型卡明示 ONNX 權重是未修改的 PrimeTTS v2.1，另附詞典及英文讀音資料。可評估封裝／前處理差異，不重複計為另一套已驗證口音模型。模型卡標示 Apache-2.0；詞典資料另列 MIT、英文字典 BSD，整體使用權利仍待查。 |

上述都是**來源聲明**。各模型對繁體輸入、多音字、台灣用語、中英混讀及字幕長度的實際表現皆未驗證；沒有任何 Mac mini M4、Windows 或 Linux 的本專案實測結果。官方在其他硬體上的 RTF 或示例不能推導本專案平台支援或最低硬體需求。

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

後續僅對通過口音來源門檻的候選，依核准的聽測方式與同一組繁體中文／台灣用語／多音字／數字／中英混讀／緊湊字幕語料，記錄原始 WAV、人工評分、載入與生成時間、RTF、記憶體、語速、離線及平台結果。評分方式、授權使用情境、效能與語音起點容許值須先人工核准。若沒有通過全部必要關卡的模型，結論保持「無合格預設模型」；不為湊候選數量而放寬口音要求。
