# P0-B1：PrimeTTS v2.1 實機可行性驗證

技術實測日期：2026-12-07；人工聽測裁決：2026-12-08（Asia/Taipei）。基線：LocalTTS `main` HEAD `212433b1b59fda0645c913a889294bb9b3d4db6d`。範圍僅限 PrimeTTS v2.1 的本機 CPU 推論；沒有產品整合、OpenSpec apply 或其他候選模型測試。

**最終裁決：台灣華語口音驗收 FAIL，正式模型選型 NO-GO。** 人工總評為「仍有很重的大陸口音」。此裁決不撤銷下列已完成的技術實測結果；PrimeTTS v2.1 不再作為正式模型候選。與其使用相同權重的 PrismVoice-TW 一併排除；PrimeTTS v1 暫緩。

## 結果與狀態

| 項目 | 狀態與觀察 |
|---|---|
| 固定版本及資產 | **PASS**：PrimeTTS 模型卡／前處理及 ONNX 固定於 Hugging Face commit `7c47a46121d7006b2fc3cf7c49349fe5a86a9c5d`，ONNX SHA256 `0cf64ad010a9b92201222533900ece31562a0181e7a8e435e5de83b3d72b4bdf`。g2pW 與 BERT tokenizer 也固定快照；完整雜湊見忽略目錄中的 `asset_manifest.json`。 |
| CPU 生成 | **PASS**：Apple M4 的 ONNX Runtime 僅使用 `CPUExecutionProvider`。聲線 0 的 10 句 × 必要語速組合，共 16/16 生成成功；聲線 1、2 各兩句成功。 |
| 音檔技術格式 | **PASS**：檢查 38 個成功輸出的 WAV，均為 16 kHz、單聲道、32 位元浮點；模型波形未剪輯、裁切、正規化或伸縮。 |
| 完全離線推論 | **PASS（程序層）**：設 `HF_HUB_OFFLINE=1`、`TRANSFORMERS_OFFLINE=1`，並在 Python 程序內攔截外連 socket；全部跑測成功，記錄的外連嘗試為 0。**PARTIAL（系統層）**：未停用 macOS 網路介面，也未驗證產品 UI 全流程。 |
| 台灣華語口音與音質 | **FAIL**：已完成三個聲線的人工聽測；總評「仍有很重的大陸口音」。各聲線結果見下方人工裁決。 |
| 授權最終核准 | **PARTIAL**：已核對公開授權標示與來源；生成聲線和預期使用情境仍須人工權利審查。 |
| 正式效能門檻與語速範圍 | **NOT_RUN**：已取得技術量測，但未設定或核准合格門檻、最大可接受語速及音質判定。 |
| 其他平台 | **NOT_RUN**：未驗證 Windows、Linux、MPS、CUDA 或 MLX。 |

### 環境與授權來源

實測環境：Mac mini，Apple M4，32 GiB RAM，macOS 27.2.1（Build 26B131），arm64；Python 3.10.22。專用 `.venv/` 依 `benchmarks/primetts-v2.1/requirements.lock.txt` 固定 45 個 Python 套件，其中 ONNX Runtime 1.22.1、g2pw 0.1.2、PyTorch 2.5.1、Transformers 4.44.2。PyTorch 是 g2pw 實際匯入但套件中繼資料未宣告的相依，已明列於 `requirements.in`。

[PrimeTTS 固定模型卡](https://huggingface.co/Luigi/PrimeTTS/blob/7c47a46121d7006b2fc3cf7c49349fe5a86a9c5d/README.md)標示 Apache-2.0，並說明 v2.1 三個聲線由 VibeVoice-Large 合成來源訓練，產品應標示為 AI 生成聲音；模型倉庫快照沒有獨立根目錄 LICENSE 檔。[g2pW 模型卡](https://huggingface.co/YC-Chen/g2pW/blob/fb4784f7dce8466a53dd4f3552f5a4c5b657b90c/README.md)與 [BERT tokenizer 模型卡](https://huggingface.co/google-bert/bert-base-chinese/blob/8f23c25b06e129b6c986331a13d8d025a92cf0ea/README.md)均標示 Apache-2.0。已安裝套件中繼資料顯示 ONNX Runtime 為 MIT、g2pw／g2p-en／Transformers／NLTK 為 Apache 類、PyTorch 為 BSD-3-Clause；這是來源標示核對，不是對聲線、語料、生成音訊或所有遞迴相依之商業使用權的法律核准。

## 方法與原始資料

語料為 `tests/fixtures/tts_zh_tw_cases.json` 與 `tests/fixtures/tts_zh_tw.srt`：台灣用語、多音字、數字／日期／金額、中英混讀，以及 0.8、2、6、7 秒等字幕時長。每句保持原文輸入官方固定版 `frontend_bopomofo.py`；ONNX 使用 `sid=0`、`noise_scale=0.667`、4 個 CPU intra-op threads。語速控制送入模型的 `length_scale=1/speed_parameter`，測 `0.8、1.0、1.25、1.5`；這是**輸入參數**，不是保證的實際語速倍率。聲線 1、2 另以 `sid=1、2` 測兩句。

載入時間只計 ONNX `InferenceSession` 建立；前處理初始化另計。每句生成時間＝`text_to_ids`＋ONNX `session.run`，不含 WAV 寫檔；RTF＝生成時間／原始音訊秒數。峰值記憶體為程序 `resource.getrusage().ru_maxrss` 高水位，包含 Python 匯入、模型及前處理，非模型權重單獨占用。前後靜音用 10 ms RMS 影格估計：RMS 大於 `max(0.001, 峰值振幅的 2%)` 算有聲；此閾值僅供量測，未作驗收門檻。字幕容納欄只比較**原始 WAV 長度**與案例時間，未實作 SRT 時間軸編排。

### Mac mini M4 CPU 量測

| 跑測 | ONNX 載入 | 前處理初始化 | 16 次生成總耗時 | 1.0 速每句總 RTF 範圍 | 程序峰值 RSS |
|---|---:|---:|---:|---:|---:|
| g2pW 上游預設 `num_workers=2` | 0.139 s | 7.212 s | 108.761 s | 1.423–7.767 | 2.105 GB |
| g2pW `num_workers=0` | 0.158 s | 0.863 s | 5.580 s | 0.075–0.151 | 2.131 GB |

兩次輸入音素序列逐項相同。預設設定的前處理每句約 6.52–6.73 秒；改為單程序後每句前處理中位數約 0.104 秒、ONNX 推論中位數約 0.213 秒。這是各設定**單次**跑測，不是統計信賴區間，也不是正式效能合格判定。單程序設定僅是基準測試的 g2pW DataLoader worker 數調整，未改模型權重或輸出音訊。

| 案例，聲線 0，g2pW workers=0 | 速度參數 | 生成耗時 | WAV 長度 | RTF | 前／後靜音 | 原始長度對字幕 |
|---|---:|---:|---:|---:|---:|---|
| 台灣用語：捷運／超商 | 1.0 | 0.288 s | 3.760 s | 0.077 | 0.110／0.170 s | 7.0 s 內 |
| 多音字：銀行／行人 | 1.0 | 0.326 s | 3.824 s | 0.085 | 0.130／0.164 s | 7.0 s 內 |
| 數字日期 | 1.0 | 0.449 s | 4.400 s | 0.102 | 0.140／0.150 s | 7.0 s 內 |
| 中英混讀：iPhone／Wi-Fi／App | 0.8 → 1.0 → 1.25 → 1.5 | 0.592 → 0.511 → 0.475 → 0.505 s | 4.112 → 3.376 → 2.928 → 2.608 s | 0.144 → 0.151 → 0.162 → 0.193 | 各檔詳見 JSON | 6.0 s 內 |
| 短字幕「請稍等。」 | 1.0 | 0.069 s | 0.848 s | 0.081 | 0.130／0.158 s | 超出 0.8 s 約 0.048 s |
| 緊湊字幕「下一站…」 | 0.8 → 1.0 → 1.25 → 1.5 | 0.300 → 0.257 → 0.204 → 0.161 s | 3.696 → 2.944 → 2.544 → 2.256 s | 0.081 → 0.087 → 0.080 → 0.071 | 各檔詳見 JSON | 四檔皆超出 2.0 s；1.5 速仍超出約 0.256 s |

完整逐句的文字、音素、耗時、RTF、記憶體、靜音、振幅、字幕原始時長比較、WAV SHA256、失敗及外連嘗試紀錄在各跑測的 `metrics.json`。不同語速的音檔僅量測長度與保存，**沒有人工判定音質或可接受語速上限**。

## 音檔與重現

下列目錄在 Git 忽略的 `outputs/`；原始權重、g2pW 模型、tokenizer 與 NLTK 資產在 Git 忽略的 `models/primetts-v2.1/`。音檔與完整量測資料不提交 Git。

| 目錄 | 內容 |
|---|---|
| `outputs/primetts-v2.1/cpu-offline-main/` | 聲線 0，上游預設 2 workers，16 WAV 與 `metrics.json` |
| `outputs/primetts-v2.1/cpu-offline-workers0/` | 聲線 0，0 workers，16 WAV 與 `metrics.json`；含 0.8／1.0／1.25／1.5 速 |
| `outputs/primetts-v2.1/cpu-offline-sid1/` | Anchen（sid 1），兩句 WAV 與量測 |
| `outputs/primetts-v2.1/cpu-offline-sid2/` | Bowen（sid 2），兩句 WAV 與量測 |
| `outputs/primetts-v2.1/offline-smoke-2/` | Xinran（sid 0）首次通過的離線煙霧測試，兩句 WAV 與量測 |

從專案根目錄重現；下載階段需要網路，推論命令在資產備妥後由程序阻擋外連。準備腳本會核對模型與 g2pW 壓縮檔 SHA256，並將 g2pW 設定指向固定 BERT tokenizer 本機快照。

```sh
uv venv .venv --python 3.10.22
uv pip sync benchmarks/primetts-v2.1/requirements.lock.txt --python .venv/bin/python
.venv/bin/python scripts/prepare_primetts_v21.py
.venv/bin/python scripts/evaluate_primetts_v21.py --offline --g2pw-workers 2 --output outputs/primetts-v2.1/replay-default
.venv/bin/python scripts/evaluate_primetts_v21.py --offline --g2pw-workers 0 --output outputs/primetts-v2.1/replay-workers0
.venv/bin/python scripts/evaluate_primetts_v21.py --offline --smoke --g2pw-workers 0 --speaker-id 1 --output outputs/primetts-v2.1/replay-sid1
.venv/bin/python scripts/evaluate_primetts_v21.py --offline --smoke --g2pw-workers 0 --speaker-id 2 --output outputs/primetts-v2.1/replay-sid2
```

每個輸出目錄須為新目錄，以免覆蓋先前音檔。原始 WAV 長度可能受模型的隨機採樣影響；比較應使用參數與量測範圍，不能要求逐位元相同。執行期間無系統層斷網；程序外連攔截與 Hugging Face 離線旗標是本輪「離線推論」的證據範圍。

## 人工聽測與選型裁決

2026-12-08 已完成 PrimeTTS v2.1 人工聽測，使用者提供的判定如下；「普通」是本次人工描述，沒有推定成量化分數。

| 聲線 | 口音 | 自然度 | 加速後清晰度 |
|---|---|---|---|
| 0 | 普通 | 普通 | 符合 |
| 1 | 普通 | 普通 | 未提供判定 |
| 2 | 不符合 | 普通 | 未提供判定 |

人工總評：「仍有很重的大陸口音」。因此**台灣華語口音驗收 FAIL，正式模型選型 NO-GO**。PrimeTTS v2.1 與使用相同權重的 PrismVoice-TW 排除；PrimeTTS v1 暫緩。上文 CPU 生成、音檔格式、離線程序與量測資料保留為技術實測紀錄，不作為口音通過證據。授權適用範圍、正式效能門檻及字幕策略未完成核准，也不再以此版本進行後續正式驗收。初次準備時曾發現上游 g2pw 未宣告 PyTorch，相依已補鎖；首次離線 tokenizer 快取失敗已用固定本機快照修正，完整通過後無未解技術阻塞。
