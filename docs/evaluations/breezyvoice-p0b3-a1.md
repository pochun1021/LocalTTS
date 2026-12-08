# P0-B3-A1：固定版官方文字正規化最小實測

基線：`main` HEAD `271448727b82d5970ad9c8ff4cdc6783c4f30cab`。本輪只測文字正規化，沒有載入 TTS 模型、生成 WAV、修改既有推論流程、執行效能測試或 apply。實測環境為 macOS arm64；Windows 與 Linux 仍 **NOT_RUN**。完整 16 句的原文、既有替代流程輸出、官方 TN 輸出及逐句差異見[結果 JSON](breezyvoice-p0b3-a1-results.json)。

## 環境與方法

本機原先沒有 Conda。下載 conda-forge 的 Miniforge3 `26.9.4-2` macOS arm64 shell 安裝檔，SHA256 `fb567612b76f4ef46de326f04425dbe381b6afc6a66c545f5043255a5ef34258` 與[官方發行資產 digest](https://github.com/conda-forge/miniforge/releases/tag/26.9.4-2)相符。Miniforge、套件快取、FST 快取及測試環境均位於 Git 忽略的 `models/breezyvoice-p0b3-a1/`；原有 BreezyVoice venv 與系統 Python 未改。

透過 conda-forge 安裝 Python **3.10.22**、Pynini **2.1.5**、OpenFst **1.8.2**、`importlib_resources` 與 pip，再以 `pip install --no-deps WeTextProcessing==1.0.3` 補上固定版官方 TN。版本與完整 conda 建置 URL 見[osx-arm64 Conda explicit lock](breezyvoice-p0b3-a1-conda-explicit.txt)及[單一 pip 套件鎖定](breezyvoice-p0b3-a1-pip-requirements.txt)。此鎖定只適用於 osx-arm64，不能直接用來聲稱其他平台已測試。

[量測腳本](../../scripts/measure_breezyvoice_p0b3_a1.py)以**R4 原始字幕 `text`** 逐句測試；日期、金額均保留原始阿拉伯數字，沒有使用 R4 預先準備的 `spoken_text`。既有替代流程由原 BreezyVoice venv 中固定版 `CustomCosyVoiceFrontEnd.text_normalize_new` 加身分 TN 直接處理同一原文；官方流程由獨立環境直接呼叫 `tn.chinese.normalizer.Normalizer.normalize`。第一組中文設定與固定版 BreezyVoice 前端一致：`remove_erhua=False, full_to_half=False`，其他參數沿用 WeTextProcessing 1.0.3 預設，其中 `traditional_to_simple=True`。第二組只把 `traditional_to_simple=False`，用於檢查繁體保留，**尚未修改上游前端**。另以一個英文純文字控制句驗證 `tn.english.normalizer.Normalizer()` 的匯入、初始化與轉換；R4 的中英混讀句在上游 `contains_chinese` 分支會走中文 normalizer，並非英文 normalizer。

比較中的「既有替代流程」包含上游 `text_normalize_new` 的後續空白與標點處理，而「官方 TN」欄是正規化器的直接輸出；因此 16／16 不同的計數是**這兩條指定文字路徑的差異**，不能把其中每個標點差異都歸因於 WeTextProcessing 規則本身。

WeTextProcessing 1.0.3 的 `Processor.build_fst` 只以 `zh_tn_tagger.fst`／`zh_tn_verbalizer.fst` 作快取檔名，**沒有把建構選項納入快取鍵**。首次兩組設定共用預設快取，得到不能判讀選項效果的[診斷紀錄](breezyvoice-p0b3-a1-shared-cache-diagnostic.json)，已明確標記無效。正式結果改用三個分開的 FST 目錄（中文上游設定、中文保留繁體設定、英文設定）重新建圖；不得把共用快取結果用作繁體保留證據。這是固定版測試與未來配置切換都需要處理的維護風險。

## 實測結果

**PASS（固定版本安裝與純文字功能）**：中英文 normalizer 均可匯入、初始化並完成轉換；16／16 句 R4 原始字幕均取得官方中文 TN 輸出。官方上游設定與既有替代流程輸出 16／16 不同，其中包含繁簡字形、英文周圍空白、數字展開與部分詞形差異。英文控制句 `The meeting starts at 9:30 on December 7, 2026.` 轉成 `The meeting starts at nine thirty on the seventh of december , twenty twenty six.`；這只證明英文 normalizer 可運行，不評定其口語自然度。

| 原始字幕摘錄 | 既有替代流程 | 官方上游設定 | 官方 `traditional_to_simple=False` |
|---|---|---|---|
| `daily_reply`：好，我晚一點再回你電話。 | 好，我晚一點再回你電話。 | 好，我晚一点再回你电话。 | 好，我晚一點再回你電話。 |
| `daily_weather`：外面好像快下雨了，出門記得帶雨傘。 | 外面好像快下雨了，出門記得帶雨傘。 | 外面好像快下雨了，出门记得带雨伞。 | 外面好像快下雨了，出門記得帶雨傘。 |
| `numbers_date`：會議訂在2026年12月7日，上午9點30分開始。 | 原始阿拉伯數字未展開 | 会议订在二零二六年十二月七日，上午九点三十分开始。 | 會議訂在二零二六年十二月七日，上午九點三十分開始。 |
| `numbers_price`：票價是新台幣1,280元，折扣後是980元。 | 原始阿拉伯數字未展開 | 票价是新台币一千两百八十元，折扣后是九百八十元。 | 票價是新台幣一千两百八十元，折扣後是九百八十元。 |
| `mixed_brand`：請打開 iPhone 的 Wi-Fi，確認 App 已更新。 | 請打開iPhone的Wi-Fi，確認App已更新。 | 请打开 iPhone 的 Wi减Fi，确认 App 已更新。 | 請打開 iPhone 的 Wi减Fi，確認 App 已更新。 |

**FAIL（上游預設繁體保留）**：`traditional_to_simple=True` 將繁體語料轉為簡體，包括 `捷運→捷运`、`資料→资料`、`電話→电话`。隔離快取後，`traditional_to_simple=False` 在 16／16 句均改變了官方輸出，12／16 句與既有替代流程輸出完全相同；其餘四句為日期、金額及兩個中英混讀案例。**PARTIAL（繁體參數適配）**：該選項保留大部分繁體字，但 `numbers_price` 仍有「一千两百八十」的簡體 `两`，因此不能宣稱完整繁體保留。

**FAIL（混讀字串保真）**：兩個中文設定都把 `Wi-Fi` 轉成 `Wi减Fi`。日期與金額的數字展開在文字層面可見，但本輪未驗證台灣華語實際發音、量詞與幣別讀法的全面適配，也沒有重測 `daily_reply`／`daily_weather` 的音質。從正常化文字不能推定音檔改善；這兩句的官方輸出除繁簡字形外沒有定位到已知品質問題的根因。

`pip check` 在此 Conda 環境回傳代碼 1，標準輸出與錯誤輸出均為空；原因尚未定位，**FAIL（套件一致性輔助檢查）**。固定版本的 metadata 需求可查到 Pynini 2.1.5 與 `importlib-resources`，兩者已安裝且官方中英文轉換通過；不能以此把 `pip check` 記成 PASS。

## 最小後續修正方向（未執行）

先維持官方 WeTextProcessing 1.0.3 作優先驗證候選。若進入整合，需在單一前處理入口明確配置 `traditional_to_simple=False`，為不同選項隔離或強制重建 FST 快取，並加上原始 R4 數字日期、中英混讀與兩個品質回歸句的文字回歸檢查。對 `Wi-Fi→Wi减Fi` 及 `兩→两` 先定位固定版規則或加入範圍明確、可測試的前後處理，再決定是否接受此版本；不應無證據地全面改寫模型輸入。這些是待人工審查的方案，尚未修改產品程式。正式模型選型仍未核准。

## 重現指令

以下從專案根目錄執行；需使用新的空目錄，勿覆寫本次環境或結果。Miniforge 安裝檔 URL 與 SHA256 如上。官方測試的 FST 快取目錄也必須乾淨並依設定隔離。`conda-explicit.txt` 是本次 osx-arm64 建置鎖定；其他平台需另外解析相同指定版本，不可將本檔跨平台使用。

```sh
curl -L --fail -o models/breezyvoice-p0b3-a1/Miniforge3-MacOSX-arm64.sh https://github.com/conda-forge/miniforge/releases/download/26.9.4-2/Miniforge3-MacOSX-arm64.sh
shasum -a 256 models/breezyvoice-p0b3-a1/Miniforge3-MacOSX-arm64.sh
bash models/breezyvoice-p0b3-a1/Miniforge3-MacOSX-arm64.sh -b -p "$PWD/models/breezyvoice-p0b3-a1/miniforge3-fresh"
CONDA_PKGS_DIRS="$PWD/models/breezyvoice-p0b3-a1/pkgs" models/breezyvoice-p0b3-a1/miniforge3-fresh/bin/conda create --prefix "$PWD/models/breezyvoice-p0b3-a1/tn-py310-fresh" --override-channels -c conda-forge python=3.10 pynini=2.1.5 importlib_resources pip -y
models/breezyvoice-p0b3-a1/tn-py310-fresh/bin/python -m pip install --no-deps -r docs/evaluations/breezyvoice-p0b3-a1-pip-requirements.txt
models/breezyvoice-p0b2/.venv/bin/python scripts/measure_breezyvoice_p0b3_a1.py --mode baseline --output models/breezyvoice-p0b3-a1/r4-identity-original-fresh.json
models/breezyvoice-p0b3-a1/tn-py310-fresh/bin/python scripts/measure_breezyvoice_p0b3_a1.py --mode official --baseline-json models/breezyvoice-p0b3-a1/r4-identity-original-fresh.json --cache-root models/breezyvoice-p0b3-a1/fst-cache-fresh --output models/breezyvoice-p0b3-a1/a1-results-fresh.json
```
