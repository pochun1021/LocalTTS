# P0-B3-B1：Mac mini M4 CPU 效能基準

基線：`main` HEAD `56be0a20f1e9c24645626fba7f12fbb2eac4590b`。本輪只用固定 BreezyVoice 模型、參考聲線、種子與既有 R4 **16 句原始字幕**量測一次完整前處理及語音輸出；未執行 100／500 段壓力測試、修改模型權重或語音生成策略、產品實作、apply。**沒有設定正式效能驗收門檻；下列為量測值，待人工審查。**

## 範圍與環境

- 主機：Mac mini、Apple M4、10 核、32 GiB RAM、arm64；macOS 27.2.1（26B131）。[環境紀錄](breezyvoice-p0b3-b1-environment.json)、[TN Python 套件](breezyvoice-p0b3-b1-tn-packages.txt)、[模型 Python 套件](breezyvoice-p0b3-b1-model-packages.txt)。模型原始程式只選 CUDA 或 CPU；本機 `torch.cuda.is_available()` 為 `False`，因此使用 CPU。
- R4 fixture SHA-256 `eb2258f295a41a5fbefbf56b36918675d78338aa40671e1f5750b0d814ca943b`，16 句原始文字與順序逐筆核對。固定種子 1986–2001。模型檔、上游來源 revision 與參考聲線均由[量測腳本](../../scripts/benchmark_breezyvoice_p0b3_b1.py)核對，實際雜湊見[模型原始 manifest](breezyvoice-p0b3-b1-audio/manifest.json)。語速為上游預設，沒有額外 speed 參數或後處理。
- 兩個 Python 程序依序執行：TN 程序用 WeTextProcessing 1.0.3、Pynini 2.1.5、Cython 0.29.37 及既有 A2 FST 快取，對每句原始字幕執行一次官方 TN 與已核准的 A2 適配；模型程序讀取 [TN 原始量測與輸入](breezyvoice-p0b3-b1-tn-confirm.json)，以 identity TN 避免再次語言正規化，再經上游 frontend 排版、g2pW、BreezyVoice 推論及 WAV 寫出。每句分段時間、實際模型文字、token ID、PCM／WAV 雜湊與記憶體高水位均見 manifest。
- Cold Start 指新的 TN 程序處理整批字幕，加上新的模型程序完成載入、參考聲線準備與第一句音檔寫出。Warm Inference 指同一模型與 g2pW converter 留在記憶體中處理第 2–16 句。FST 與模型檔本來就在磁碟上；未清除 OS 頁面快取，因此這不是冷磁碟或重建 FST 測試。

## 結果

原始 `/usr/bin/time -l` 紀錄：[TN 程序](breezyvoice-p0b3-b1-tn-confirm.log)、[模型程序](breezyvoice-p0b3-b1-model-process.log)；可重算的[彙總 JSON](breezyvoice-p0b3-b1-summary.json)。耗時為單次 monotonic wall time；RTF = 耗時／輸出音訊時長，數值愈小代表處理愈快。

| 指標 | 量測值 |
|---|---:|
| 16 句音訊總長 | 95.167 秒 |
| TN 程序完整 wall time | 0.11 秒 |
| TN 模組匯入／normalizer 初始化／16 句 TN 合計 | 14.779／26.854／17.511 毫秒 |
| 模型程序完整 wall time | 938.60 秒 |
| 模型模組匯入／模型載入／g2pW converter 初始化／參考聲線準備 | 1.544／3.476／0.509／1.007 秒 |
| 模型程序開始至首句推論前 | 8.164 秒 |
| 16 句 g2pW／TTS 推論／WAV 寫出合計 | 2.381／927.591／0.013 秒 |
| Cold First Audio（含 TN 批次與首句寫出） | 58.378 秒；RTF 12.415 |
| Warm 15 句 TTS 推論 RTF／含逐句 TN、frontend、g2pW、WAV 的 RTF | 9.700／9.726 |
| 全 16 句 TTS 推論 RTF／完整兩程序 wall RTF | 9.747／9.864 |
| TN／模型程序峰值 RSS | 35,520,512／10,550,329,344 bytes |
| 完整流程峰值 RSS | 10,550,329,344 bytes |

完整流程峰值是兩個**依序**執行的子程序峰值 RSS 取最大值，未計入控制用 shell；原始 `time -l` 另記錄 peak memory footprint 為 TN 21,217,856 bytes、模型 10,441,614,216 bytes。Cold First Audio 由 TN 程序 wall time、模型程序內的 setup 與首句 frontend／g2pW／推論／寫檔時間相加，未計首句寫後驗證、manifest 寫入及 Python 啟動至腳本計時起點的極短區間。完整流程 wall RTF 則採兩個外部程序總 wall time，包含上述開銷。第 1 句在 manifest 中的逐句 pipeline RTF 僅含逐句階段，不含 cold setup；應以本表 Cold First Audio 指標看冷啟動。

| 案例 | 音長 s | 推論 RTF | 逐句流程 RTF* |
|---|---:|---:|---:|
| tw_terms | 4.70 | 10.642 | 10.656 |
| tw_daily | 5.58 | 9.713 | 9.728 |
| daily_weather | 5.12 | 9.878 | 9.895 |
| daily_reply | 3.23 | 12.241 | 12.249 |
| knowledge_encryption | 7.74 | 8.954 | 9.001 |
| knowledge_earthquake | 9.29 | 8.651 | 8.680 |
| mixed_brand | 5.26 | 9.891 | 9.903 |
| mixed_abbrev | 4.68 | 10.276 | 10.292 |
| poly_bank | 7.24 | 8.895 | 8.910 |
| poly_weight | 4.39 | 10.635 | 10.656 |
| poly_music | 4.42 | 10.759 | 10.803 |
| numbers_date | 6.52 | 9.317 | 9.349 |
| numbers_price | 7.49 | 9.335 | 9.361 |
| srt_short | 1.35 | 21.805 | 21.813 |
| srt_tight | 5.14 | 10.045 | 10.062 |
| long_explanation | 13.00 | 8.690 | 8.727 |

\*逐句流程含各句 TN、frontend、g2pW、推論與 WAV 寫出，**不含**程序初始化與輸出驗證。逐句精確音長與未四捨五入的時間見 manifest。16 個輸出均已核對為 22,050 Hz、單聲道、float WAV，音檔與其紀錄的 SHA-256 一致。

## 研究結束及限制

使用者已根據 A3 六筆模型輸入、PCM、格式與取樣數和既有 R4 完全一致，**核准豁免新的人工回歸聽測**，沿用既有 R4 人工評價；本輪**沒有執行新聽測**。文字前處理研究在 A3 結束，保留 [A2 已知限制](breezyvoice-p0b3-a2.md)：專有名詞僅保護明確清單，`两→兩` 適配仍具全域映射限制，官方數學規則仍可能輸出簡體字，未驗證所有台灣慣用讀法。B1 只量測既定路徑，不擴大文字規則研究。

本次為單輪、固定順序的 16 句基準。沒有重複樣本、變異估計、冷磁碟、負載隔離或 100／500 句壓力測試。短句 `srt_short` 的 RTF 21.805 反映短音長下的固定開銷比例；不從單次數值推導產品效能結論。

## 重現

從專案根目錄執行；腳本拒絕覆寫既有 JSON 或音檔目錄。下列 `RECHECK` 路徑供另一次獨立重跑。macOS `/usr/bin/time -l` 的系統資源查詢需要可讀取 sysctl 的執行環境。保持既有模型、FST 快取、兩個 Python 環境與離線設定。

```sh
env -u PIP_QUIET PYTHONDONTWRITEBYTECODE=1 /usr/bin/time -l models/breezyvoice-p0b3-a1/tn-py310/bin/python scripts/benchmark_breezyvoice_p0b3_b1.py tn --output docs/evaluations/breezyvoice-p0b3-b1-tn-RECHECK.json > docs/evaluations/breezyvoice-p0b3-b1-tn-RECHECK.log 2>&1
HF_HOME=models/breezyvoice-p0b2/hf-cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUTF8=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/private/tmp/localtts-breezy-mpl XDG_CACHE_HOME=/private/tmp/localtts-breezy-cache /usr/bin/time -l models/breezyvoice-p0b2/.venv/bin/python scripts/benchmark_breezyvoice_p0b3_b1.py tts --source models/breezyvoice-p0b2/source --model models/breezyvoice-p0b2/checkpoint --g2pw-model models/breezyvoice-p0b2/G2PWModel --bert-tokenizer models/breezyvoice-p0b2/bert-base-chinese --tn-plan docs/evaluations/breezyvoice-p0b3-b1-tn-RECHECK.json --output docs/evaluations/breezyvoice-p0b3-b1-audio-RECHECK > docs/evaluations/breezyvoice-p0b3-b1-model-RECHECK.log 2>&1
python3 scripts/benchmark_breezyvoice_p0b3_b1.py summarize --tn-plan docs/evaluations/breezyvoice-p0b3-b1-tn-RECHECK.json --manifest docs/evaluations/breezyvoice-p0b3-b1-audio-RECHECK/manifest.json --tn-log docs/evaluations/breezyvoice-p0b3-b1-tn-RECHECK.log --model-log docs/evaluations/breezyvoice-p0b3-b1-model-RECHECK.log --output docs/evaluations/breezyvoice-p0b3-b1-summary-RECHECK.json
```
