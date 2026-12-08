# P0-B3-A：完整前處理與跨平台相依性排查

基線：`main` HEAD `141b45e8cd4afbac6ef46344f5081dd136c827c4`。本輪僅研究與唯讀實測；未安裝依賴、重新生成音檔、修改模型、執行效能測試或 apply。上一階段的[R4 人工裁決](breezyvoice-p0b2-r4.md)為符合 14／16、普通 2／16、不符合 0／16；BreezyVoice 列為**優先整合模型**，正式選型**尚未核准**。`daily_reply` 的非母語感與 `daily_weather` 的機械感已保存為[回歸聽測案例](../../tests/fixtures/breezyvoice_p0b2_quality_regressions.json)。局部語音品質研究已結束。

## 已確認的呼叫鏈與相依性

固定版上游 `cosyvoice/cli/frontend.py` 在匯入時先嘗試 `ttsfrd`；若匯入失敗，立即匯入 `tn.chinese.normalizer` 與 `tn.english.normalizer`，並在前端初始化時建立兩個 WeTextProcessing normalizer。`single_inference.py` 的 `text_normalize_new` 也依同一 `use_ttsfrd` 分支呼叫官方正規化，再處理空白、標點與括號。R2–R4 為了在 macOS 執行，於匯入前以 `install_identity_normalizer()` 注入身分正規化替代模組；因此這些音檔**沒有驗證完整官方 TN**。R4 的兩句阿拉伯數字在測試語料中預先指定中文口語 `spoken_text`，也不等於官方數字正規化結果。

固定版上游 [requirements.txt](https://github.com/mtkresearch/BreezyVoice/blob/d592c9d3e8927a0f53f68616387060dcd32a05ea/requirements.txt) 指定 `WeTextProcessing==1.0.3`，另列 `ttsfrd-0.3.9-cp310-cp310-linux_x86_64.whl` 與其 dependency wheel。[PyPI 的 WeTextProcessing 1.0.3 中繼資料](https://pypi.org/project/WeTextProcessing/1.0.3/)指定 `pynini==2.1.5`、`importlib-resources`。WeTextProcessing [官方說明](https://github.com/wenet-e2e/WeTextProcessing/blob/master/README.md)明示其 TN／ITN 規則由 Pynini 與 OpenFst 的 WFST 建構，涵蓋數字、日期、時間、幣別與單位。Pynini [官方安裝文件](https://github.com/kylebgorman/pynini/blob/master/README.md)則明示本機編譯需要 OpenFst 與 C++ 工具鏈，並建議 macOS／Windows／Linux 使用 conda-forge 預編譯套件。因此「完整官方 WeTextProcessing」無法在不提供 Pynini／OpenFst 執行依賴的情況下等價重現。

## 平台證據與邊界

| 環境 | 官方／發行來源證據 | 此專案實測狀態 |
|---|---|---|
| macOS arm64，Python 3.10 | [Pynini 2.1.5 PyPI 發行檔](https://pypi.org/project/pynini/2.1.5/#files)無 macOS wheel；[conda-forge 套件索引](https://anaconda.org/conda-forge/pynini/files)有 `osx-arm64` 的 2.1.5／Python 3.10 建置。 | **FAIL（完整官方 TN 匯入）**：現有專用 venv 沒有 `tn`、`pynini`、`ttsfrd`；直接 `from tn.chinese.normalizer import Normalizer` 回報 `ModuleNotFoundError: No module named 'tn'`。R4 替代流程可執行，不能證明官方 TN 可執行。 |
| macOS x86_64，Python 3.10 | 同一 PyPI 版本無 macOS wheel；conda-forge 有 `osx-64` 建置。 | **NOT_RUN**：沒有本專案安裝或端到端驗證。 |
| Windows x86_64，Python 3.10 | 同一 PyPI 版本無 Windows wheel；[Pynini 官方文件](https://github.com/kylebgorman/pynini/blob/master/README.md)與 [WeTextProcessing 官方 CI](https://github.com/wenet-e2e/WeTextProcessing/blob/master/.github/workflows/unittest.yml)採 conda-forge Pynini；套件索引有 `win-64` 的 2.1.5／Python 3.10 建置。 | **NOT_RUN**：沒有本專案安裝或端到端驗證；官方當前 CI 的套件測試也不等於本專案固定版加模型推論。 |
| Linux x86_64，Python 3.10 | Pynini 2.1.5 PyPI 有 `cp310` manylinux x86_64 wheel；conda-forge 有 `linux-64` 建置；上游另列 Linux x86_64 的 `ttsfrd` wheel。 | **NOT_RUN**：沒有 Linux 主機實測。現有模型檔集合未包含 `CosyVoice-ttsfrd/resource`，即使能匯入 `ttsfrd`，其初始化所需資源仍須另行核實。 |
| Linux arm64、Windows arm64 或其他 Python 版本 | 上述固定版 PyPI wheel 清單不足以建立可用性；不能從其他平台推論。 | **NOT_RUN／未驗證**。 |

上述 conda-forge 建置存在性是**可行安裝路徑的證據**，不是相依解析、官方正規化輸出、BreezyVoice 前端或模型在該平台已通過測試的證據。WeTextProcessing 當前 README 與 CI 顯示其專案有跨平台安裝及測試路徑，但本案使用的 1.0.3 固定版、繁體中文語料、混讀、資源與模型組合仍須獨立驗證。這也不代表 `ttsfrd` 官方支援 macOS／Windows：固定版 wheel 明確標記 Linux x86_64。

## 方案評估與最小修正建議（未執行）

1. **完整官方 TN，優先驗證**：維持固定版 WeTextProcessing 1.0.3／Pynini 2.1.5 與現有 BreezyVoice 前端，不改模型。於獨立、可丟棄的測試環境以 conda-forge 提供 Pynini／OpenFst 的預編譯套件，僅在有相容 wheel 的 Linux x86_64 考慮既有 pip 路徑。先只呼叫中英文 normalizer，將 R4 的數字、日期、混讀及兩個品質回歸句的輸出與 token 記錄，再評估模型端到端。此路徑能保留官方規則，但引入原生相依與每平台環境驗證；本輪沒有安裝或執行。
2. **受限替代方案**：若產品必須在無 Pynini 的環境執行，可只對明確列出的字幕格式實作小範圍、具版本與測試的文字轉換，並把不支援的格式顯示為需人工確認。R4 的 `spoken_text` 是兩句測試資料，不是通用日期／金額規則。此方案可減少系統相依，但**不等價於完整官方 TN**，不能據此宣稱數字、幣別、縮寫或混讀全面支援。
3. **建議的最小程式邊界**：後續若核准實作，將正規化選擇封裝在單一前處理入口，明示使用「官方 WeTextProcessing」或「受限替代」，並記錄原文、正規化輸出與實際模型輸入；缺少官方依賴時回報可診斷錯誤，不以全域 `sys.modules` 注入當產品回退。沿用既有 g2pw、模型與音訊路徑，不引入新的 TTS 框架。先完成各平台純文字案例驗證，再決定是否需要生成音訊。

**本輪結論：PARTIAL（研究與本機診斷完成；跨平台完整官方前處理未實測）**。官方完整前處理的固定版相依鏈與 macOS 本機阻礙已確認；conda-forge 是有對應建置的候選路徑，並非已核准的產品依賴。下一關由人工審查完整官方 TN 與受限替代方案的取捨，正式模型選型仍待核准。

後續已核准優先驗證完整官方 TN；固定版本在 macOS arm64 的獨立 Conda 環境可完成純文字初始化與轉換，繁體保留及混讀的實際差異見 [P0-B3-A1 報告](breezyvoice-p0b3-a1.md)。本段是 A1 的後續結果，不回溯改寫 A 階段當時的未驗證狀態。
