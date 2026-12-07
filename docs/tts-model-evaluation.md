# LocalTTS P0-A：本機 TTS 候選模型研究

查核日期：2026-12-07（Asia/Taipei）
範圍：官方 Hugging Face 模型卡與檔案清單、專案原始碼及官方文件的桌面研究。**未下載權重、安裝依賴、執行推論或聽測。** 此文件是選型輸入，不是模型、授權或效能核准紀錄。

## 判讀方式

- **官方確認（O）**：指定版本的模型卡、官方文件或原始碼明示該能力；僅代表來源如此記載，不代表已在 LocalTTS 實測。
- **推測（I）**：由相依框架、程式路徑或示例推得可行性；尚不能宣稱支援。
- **待實測（T）**：來源未證實，或必須用目標硬體、繁體中文語料與離線環境驗證。
- 「支援 Chinese」**不等於**支援繁體字輸入、中英混讀或自然台灣華語。四個候選的台灣華語品質均為 **T**。macOS、Windows、Linux 的產品支援狀態也均為 **T**，以下僅列官方安裝／程式證據。

## 候選比較

| 項目 | Qwen3-TTS 0.6B CustomVoice | CosyVoice2 0.5B | F5-TTS v1 Base | MeloTTS Chinese |
|---|---|---|---|---|
| 繁中／台灣華語 | O：Chinese 與中文固定聲線；T：繁體字及台灣華語口音 | O：中文零樣本示例（簡體）；T：繁體字及台灣華語 | I：推論文件涉及中文讀法；T：此權重的繁中與台灣華語 | O：Chinese 聲線；T：繁體字及台灣華語 |
| 中英混讀 | O：各自支援 Chinese、English；T：同一句混讀 | O：中英文各自示例；T：同一句混讀 | I：推論文件提及中英文文字處理；T：混讀品質 | O：官方明示中文聲線可中英混讀；T：實際發音 |
| 權重／程式授權 | O：模型 Apache-2.0；程式 Apache-2.0 | O：模型 Apache-2.0；程式 Apache-2.0 | O：權重 CC-BY-NC-4.0；程式 MIT。商用情境不得直接將此權重視為可用 | O：模型與程式均標示 MIT |
| 固定聲線／Voice Cloning | O：CustomVoice 提供固定聲線；此變體沒有官方 Voice Cloning API。另有獨立 Base 權重提供短參考音訊克隆 | O：零樣本參考音訊與聲線保存 API | O：推論 API 要求參考音訊，具參考聲線生成流程 | T：此候選未見官方內建克隆流程 |
| 語速控制 | T：此變體未見明確數值語速 API；外部保音高時間伸縮另測 | O：推論 API 有 `speed` 參數；可接受範圍與音質 T | O：推論 API 有 `speed` 參數；可接受範圍與音質 T | O：`tts_to_file(..., speed=...)`；可接受範圍與音質 T |
| CPU | I：所用框架可能可執行；官方示例主要為 CUDA，完整路徑 T | O：原始碼無 CUDA 時選 CPU 並停用部分加速；效能 T | O：裝置選擇程式回退 CPU；效能 T | O：原始碼選 CPU，官方宣稱 CPU 即時；本專案效能 T |
| NVIDIA CUDA | O：官方示例使用 `cuda:0`；特定 GPU 相容性 T | O：原始碼與 CUDA 加速路徑；特定 GPU 相容性 T | O：裝置選擇程式支援 CUDA；特定 GPU 相容性 T | O：裝置選擇程式支援 CUDA；特定 GPU 相容性 T |
| Apple Metal／MPS | T：未找到此模型官方 MPS 路徑 | T：原始碼選 CPU／CUDA，未見 MPS 選擇 | O：原始碼選擇 MPS，並設 PyTorch MPS fallback；完整推論與效能 T | O：原始碼可選 MPS；完整推論與效能 T |
| MLX | T：未找到此候選官方 MLX Backend | T：未找到官方 MLX Backend | T：未找到官方 MLX Backend | T：未找到官方 MLX Backend |
| macOS／Windows／Linux | T／T／T：官方 CUDA 範例不足以證明三平台 | T／T／T：有依平台選 ONNX Runtime 的設定，但安裝文件使用 Linux wheel | T／T／T：跨平台裝置選擇程式不等於完整安裝驗證 | O：文件提供 Linux、macOS 原生安裝及 Windows／macOS Docker 建議；三平台實際流程仍 T |
| Hugging Face 主要權重大小 | O：約 1.812 GB 主模型 + 0.682 GB speech tokenizer，合計約 2.494 GB | O：選定 LLM／flow／hift／speaker／tokenizer 檔案合計約 3.082 GB；倉庫另有其他檔案 | O：v1 Base 單一 checkpoint 約 1.348 GB；vocoder 與依賴另計 | O：Chinese checkpoint 約 0.208 GB；依賴另計 |
| 最低硬體需求 | T：模型卡未給可驗收的 CPU、RAM、VRAM 下限 | T：未給可驗收的最低需求 | T：未給可驗收的最低需求 | T：官方「CPU 即時」不是最低硬體規格 |
| 完全離線 | I：可預載並以本機路徑載入；完整啟動至 WAV 的無網路流程 T | I：官方示例使用本機模型目錄；所有依賴與前處理離線性 T | I：可指定本機 checkpoint；vocoder、字音處理與快取離線性 T | I：可指定本機 config／checkpoint；前處理與依賴離線性 T |

**大小口徑**：上表是 Hugging Face API 回傳的特定檔案位元組數換算為十進位 GB，不是下載總量、執行期 RAM／VRAM，也不是最低硬體要求。CosyVoice2 倉庫還有替代 tokenizer、ONNX 與其他檔案；F5-TTS 倉庫有多個替代 checkpoint，不能把替代版本相加當成單次部署需求。

## 候選判讀與風險

1. **MeloTTS Chinese：CPU 相容性與中英混讀的優先煙霧測試候選。** 官方文件明示中英混讀及 CPU 即時推論，程式有 CPU／CUDA／MPS 選擇，權重較小。Windows 官方建議 Docker 以避開相容性問題；台灣華語自然度、繁體字讀法、語速縮短後品質及完整離線仍未知。[模型卡](https://huggingface.co/myshell-ai/MeloTTS-Chinese/blob/af5d207a364ea4208c6f589c89f57f88414bdd16/README.md)、[官方 README](https://github.com/myshell-ai/MeloTTS/blob/209145371cff8fc3bd60d7be902ea69cbdb7965a/README.md)、[安裝文件](https://github.com/myshell-ai/MeloTTS/blob/209145371cff8fc3bd60d7be902ea69cbdb7965a/docs/install.md)、[裝置與語速程式](https://github.com/myshell-ai/MeloTTS/blob/209145371cff8fc3bd60d7be902ea69cbdb7965a/melo/api.py)。
2. **Qwen3-TTS 0.6B CustomVoice：固定聲線的品質比較候選。** 官方列 Chinese／English 與中文聲線，模型卡是 Apache-2.0；官方推論示例採 CUDA。它未明示台灣聲線、同句中英混讀、數值語速控制或 Apple Backend。Voice Cloning 屬同系列的獨立 Base 變體，不應把 Base 能力套到 CustomVoice。[CustomVoice 模型卡](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice/blob/85e237c12c027371202489a0ec509ded67b5e4b5/README.md)、[官方模型表與使用說明](https://github.com/QwenLM/Qwen3-TTS/blob/022e286b98fbec7e1e916cb940cdf532cd9f488e/README.md)、[Base 變體模型卡](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base/blob/5d83992436eae1d760afd27aff78a71d676296fc/README.md)。
3. **CosyVoice2 0.5B：參考聲線與語速控制的比較候選。** 官方 CosyVoice2 範例分別展示中、英文零樣本生成；程式碼提供 `speed`、CPU fallback 與 CUDA 路徑。其模型卡目前也刊載 CosyVoice3 特性，不能把 CosyVoice3 的方言或速度描述直接歸給 CosyVoice2。安裝步驟的 Linux 專用 wheel 及 Windows／macOS 相依需要逐平台釐清。[模型卡與 CosyVoice2 範例](https://huggingface.co/FunAudioLLM/CosyVoice2-0.5B/blob/eec1ae6c79877dbd9379285cf8789c9e0879293d/README.md)、[推論 API](https://github.com/QwenAudio/CosyVoice/blob/074ca6dc9e80a2f424f1f74b48bdd7d3fea531cc/cosyvoice/cli/cosyvoice.py)、[CPU／CUDA 裝置選擇](https://github.com/QwenAudio/CosyVoice/blob/074ca6dc9e80a2f424f1f74b48bdd7d3fea531cc/cosyvoice/cli/model.py)、[相依清單](https://github.com/QwenAudio/CosyVoice/blob/074ca6dc9e80a2f424f1f74b48bdd7d3fea531cc/requirements.txt)。
4. **F5-TTS v1 Base：保留為非商用或授權另行取得時的參考候選。** 官方程式支援 CPU／CUDA／MPS 裝置選擇，推論 API 有語速與參考音訊參數；官方 README 說明程式 MIT、預訓練權重 CC-BY-NC。繁體字與中英混讀品質、台灣華語及完整離線均待測。若產品預期商用，在取得合適授權前不得以此權重作預設模型。[權重模型卡](https://huggingface.co/SWivid/F5-TTS/blob/84e5a410d9cead4de2f847e7c9369a6440bdfaca/README.md)、[授權說明](https://github.com/SWivid/F5-TTS/blob/e37d1844d5f9d0aa3e8f83bdea4ca84728afe3ac/README.md)、[推論 API](https://github.com/SWivid/F5-TTS/blob/e37d1844d5f9d0aa3e8f83bdea4ca84728afe3ac/src/f5_tts/api.py)、[裝置選擇](https://github.com/SWivid/F5-TTS/blob/e37d1844d5f9d0aa3e8f83bdea4ca84728afe3ac/src/f5_tts/device_utils.py)。

授權查核須分開記錄**程式碼、模型權重、附加依賴與聲線／參考音訊**。Apache-2.0 或 MIT 的模型標籤，不自動證明內建聲線、克隆參考音訊及生成結果在預期使用情境中的權利已釐清；Voice Cloning 測試應使用取得明確同意的聲音。F5-TTS 的非商用權重限制是本輪最明確的授權阻礙。最終授權適用範圍仍須人工核准。

## 建議的實機測試與人工關卡

1. **先核准測試規則**：由專案負責人確認預期使用情境、授權檢查表、台灣華語聽測評分表、語速可接受範圍、生成延遲與記憶體門檻，以及語音實際起點的容許值。此處不擅自設定合格數字。
2. **使用同一組可重跑語料**：繁體中文日常句、台灣常用詞、多音字、數字／日期／單位、英文品牌與縮寫、同句中英混讀、短而緊湊的 SRT 段落。保留輸入、設定、生成 WAV 與匿名聽測結果；由熟悉台灣華語者評估口音、發音、韻律與自然度。
3. **建立平台矩陣**：在可用環境分別測 CPU 基本路徑，再測 NVIDIA CUDA 與 Apple MPS／Metal；MLX 僅在找到對應官方或可審核的 Backend 並完成驗證後納入。Mac mini M4（32GB）作初期環境，Windows RTX 5080 Laptop（16GB）可作另一環境；Linux、其他 GPU 或未完成的組合標示「尚未驗證」。記錄作業系統、架構、驅動、Backend、模型版本及失敗原因。
4. **記錄可比較數據**：冷啟動時間、每句及整份 SRT 生成時間、real-time factor、CPU／RAM／VRAM 峰值、磁碟占用、輸出錯字與空白音訊比例。對語速參數測多個倍率，逐一聽測並計算可容納率；任一倍率在人工核准前不得成為產品預設。
5. **驗證時間軸與離線**：模型與所有相依資產準備完成後，阻斷網路，從本機 UI 啟動到下載 WAV 完整跑一次。量測前置、段間及尾端靜音、每段實際可聽語音起點；以多段超時字幕檢查一次彙整結果及 UI 已處理／總段落／超時數。失敗時不得交付部分完成 WAV。
6. **提交選型供人工核准**：以相同語料、證據與門檻比較候選。若台灣華語、授權、效能或離線關卡未達標，保留「無合格預設模型」結論；不把未測平台宣稱已支援。

## 來源與版本

以下均為 2026-12-07 查核的**來源快照**；Hugging Face commit 為模型卡與檔案清單版本，GitHub commit 為程式／文件版本。原始 Hugging Face API 的 `siblings.size` 用於上表權重大小計算。

| 候選 | Hugging Face 模型與 commit | 官方程式／文件 commit |
|---|---|---|
| Qwen3-TTS 0.6B CustomVoice | [Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice/tree/85e237c12c027371202489a0ec509ded67b5e4b5) · `85e237c12c027371202489a0ec509ded67b5e4b5` | [QwenLM/Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS/tree/022e286b98fbec7e1e916cb940cdf532cd9f488e) · `022e286b98fbec7e1e916cb940cdf532cd9f488e` |
| CosyVoice2 0.5B | [FunAudioLLM/CosyVoice2-0.5B](https://huggingface.co/FunAudioLLM/CosyVoice2-0.5B/tree/eec1ae6c79877dbd9379285cf8789c9e0879293d) · `eec1ae6c79877dbd9379285cf8789c9e0879293d` | [QwenAudio/CosyVoice](https://github.com/QwenAudio/CosyVoice/tree/074ca6dc9e80a2f424f1f74b48bdd7d3fea531cc) · `074ca6dc9e80a2f424f1f74b48bdd7d3fea531cc` |
| F5-TTS v1 Base | [SWivid/F5-TTS](https://huggingface.co/SWivid/F5-TTS/tree/84e5a410d9cead4de2f847e7c9369a6440bdfaca) · `84e5a410d9cead4de2f847e7c9369a6440bdfaca` | [SWivid/F5-TTS](https://github.com/SWivid/F5-TTS/tree/e37d1844d5f9d0aa3e8f83bdea4ca84728afe3ac) · `e37d1844d5f9d0aa3e8f83bdea4ca84728afe3ac` |
| MeloTTS Chinese | [myshell-ai/MeloTTS-Chinese](https://huggingface.co/myshell-ai/MeloTTS-Chinese/tree/af5d207a364ea4208c6f589c89f57f88414bdd16) · `af5d207a364ea4208c6f589c89f57f88414bdd16` | [myshell-ai/MeloTTS](https://github.com/myshell-ai/MeloTTS/tree/209145371cff8fc3bd60d7be902ea69cbdb7965a) · `209145371cff8fc3bd60d7be902ea69cbdb7965a` |
