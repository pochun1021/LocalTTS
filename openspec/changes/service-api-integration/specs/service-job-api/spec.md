# Spec Delta

## Purpose

讓多個地端系統以彼此隔離的非同步工作提交文字或 SRT、查詢進度、取得完整 WAV，並在明確的期限後清理結果。

## ADDED Requirements

### Requirement: 分離 MVP 驗收關卡
Functional、Performance 與 Security Gate SHALL 各自以對應證據判定，不得以一個 Gate 的 PASS 代替另一 Gate。既有 C-P0 安全 FAIL SHALL 保留，且不得因受控 loopback 地端開發繼續而改判 PASS。MVP 功能完成後 SHALL 另行 Security Hardening，對依賴升級、漏洞修補及模型／HTTP 回歸重新驗收。未通過正式安全驗收與必要權利核准前 SHALL 不公開部署；開發中發現可直接利用的重大漏洞 SHALL 優先處理。

#### Scenario: 功能驗收與安全失敗並存
- **WHEN** 固定 16 句、SRT 或 HTTP 流程通過，但舊依賴仍有未解安全公告
- **THEN** 對應功能可依真實證據標 PASS，Security 維持 FAIL，服務僅限受控地端驗證

#### Scenario: 效能或平台未實測
- **WHEN** 只有 Mac CPU 或假引擎結果，尚無 Windows CUDA／CPU 實測
- **THEN** Windows Performance 與 CUDA 功能不得標 PASS，並保留待驗證項目

### Requirement: API v1 版本邊界
所有新的業務端點 SHALL 使用 `/v1` 前綴；初版 SHALL 提供 `/v1/health` 回報 API 行程健康及版本，而不宣稱模型或 Worker 可用。未知版本 SHALL 回傳 404 與可辨識的版本錯誤，不得自動映射至 v1；既有本機 Web UI 路徑不因版本管理而改名。每階段 OpenAPI SHALL 只列出已實作端點。

#### Scenario: 不支援的版本
- **WHEN** 呼叫端請求 `/v2/jobs` 而 v2 尚未提供
- **THEN** 系統回覆可辨識的 404 版本錯誤，不執行任何 v1 工作

#### Scenario: Phase A 健康檢查
- **WHEN** 獨立 HTTP Client 請求 `/v1/health`
- **THEN** 回覆顯示 API 版本與行程可回應，且不以此聲稱模型、GPU 或 Job Worker 已通過驗證

### Requirement: 獨立的非同步工作
系統 SHALL 透過 `/v1` API 分別接受文字 JSON 與原始 UTF-8 SRT，為每次被接受的提交回傳不可猜測的獨立 Job ID、初始狀態與查詢位置；接受提交 SHALL 不表示生成已成功。每個 Job SHALL 綁定已認證的呼叫端，呼叫端只能查詢、取消及下載自己的工作。

#### Scenario: 提交成功
- **WHEN** 已授權呼叫端提交符合限制的文字或 SRT
- **THEN** 系統回傳 Job ID 與初始狀態，呼叫端可用該 ID 查詢其進度

#### Scenario: 多個呼叫端
- **WHEN** 兩個呼叫端各自提交工作
- **THEN** 各自查詢及下載只會取得自己工作的狀態與音訊

#### Scenario: 無效文字
- **WHEN** 呼叫端提交空白、無效編碼或超過已公布長度上限的文字
- **THEN** 系統以可辨識的輸入錯誤拒絕，且不建立可執行工作

### Requirement: 自動產生 API 文件
系統 SHALL 以 FastAPI 路由及 schema 自動提供 OpenAPI 與 Swagger UI，涵蓋文字、SRT、Job 狀態、取消、WAV 下載、認證及錯誤回覆；Swagger UI 資產 SHALL 在離線部署時由本機供應。規格 SHALL 與 HTTP 契約測試一致，不得把提案端點記為現行可用。

#### Scenario: 檢視 API 文件
- **WHEN** 已獲准的呼叫端開啟 `/openapi.json` 或 `/docs`
- **THEN** 可看到與實際版本端點及認證方式一致的規格和互動文件

### Requirement: 明確的資源與排程限制
系統 SHALL 公布 SRT 大小及時間軸、文字長度、排隊、磁碟與同時推論上限，超出限制時 SHALL 回傳可辨識的錯誤，不得無界占用 GPU、CPU、記憶體或磁碟。系統 SHALL 以本機 SQLite 及檔案保存待處理工作與結果，僅由單一推論 Worker 序列執行；限制值須以目標 Windows 實測及整合需求核准後設定。

#### Scenario: 容量已滿
- **WHEN** 新工作超出已公布的排隊或同時工作上限
- **THEN** 系統拒絕提交並回傳可供呼叫端判斷是否重試的狀態與錯誤碼

#### Scenario: 多件工作排隊
- **WHEN** 不同呼叫端在有空餘容量時提交多件工作
- **THEN** 每件工作有獨立 ID 與狀態，並由唯一 Worker 依接受順序執行，沒有並行模型推論

#### Scenario: 單一資料目錄被重複啟動
- **WHEN** 第二個服務行程嘗試使用同一資料目錄
- **THEN** 啟動被拒絕，不會出現第二個推論 Worker 或競爭寫入 SQLite／WAV

### Requirement: 狀態、錯誤與完整 WAV
系統 SHALL 提供按 Job ID 查詢的 queued、running、cancel_requested、done、failed、cancelled、expired 狀態及建立／更新時間、型別、進度與錯誤碼。合法轉移為 queued → running／cancelled／failed、running → cancel_requested／done／failed、cancel_requested → cancelled／failed，以及 terminal → expired；terminal 不得重新開始。SRT SHALL 保留可辨識的段落進度、超時與推論錯誤。只有 done 工作 SHALL 提供完整的 22,050 Hz 單聲道 PCM16 WAV；SRT SHALL 維持既有時間軸與全成或全敗契約，文字 SHALL 不套用 SRT 時間窗。

#### Scenario: 長篇工作執行中
- **WHEN** 工作已被接受且仍在處理
- **THEN** 查詢會顯示可用進度，下載不會返回未完成音訊

#### Scenario: 生成失敗
- **WHEN** 一段或多段音訊超出 SRT 時間窗或推論失敗
- **THEN** 工作顯示失敗及可辨識原因，且沒有可下載的完成 WAV

#### Scenario: 文字生成成功
- **WHEN** 已接受的文字工作由既有推論引擎完整生成
- **THEN** 下載是可播放的單聲道 PCM16 WAV，狀態載明實際裝置，不含虛構的 SRT 段落超時

#### Scenario: 取消與完成競態
- **WHEN** running 工作接近完成時擁有者提出取消
- **THEN** 原子狀態判定只允許取消先被接受並最終 cancelled，或完成先被提交而取消收到 409；不得同時標示 done 與 cancelled

### Requirement: 實際裝置及 Fallback 可觀測性
Job 狀態 SHALL 區分請求裝置與實際裝置，並提供各元件實際裝置、裝置事件及受控 Fallback 原因；尚未載入模型時實際裝置 SHALL 為 null。已辨識的不支援 CUDA 算子才可依既有契約以新的 CPU 模型重試；其他 CUDA 錯誤 SHALL 失敗並保留受控診斷證據。對外事件不得暴露本機路徑或堆疊，CPU 成功不得標成 CUDA 通過。

#### Scenario: CUDA 算子不支援
- **WHEN** auto 模式發生既有引擎辨識出的不支援 CUDA 算子並以 CPU 完成
- **THEN** 狀態標示請求 auto、實際 CPU、元件裝置及 Fallback 原因，診斷保留原始 CUDA 失敗證據

#### Scenario: 其他 CUDA 失敗
- **WHEN** CUDA 發生不屬於受控 Fallback 的錯誤
- **THEN** Job 為 failed，狀態與診斷不把它記為 CPU 成功或 CUDA 通過

### Requirement: 有界的結果生命週期
系統 SHALL 分別定義排隊、執行、取消、terminal 結果保留及 tombstone 保留期限。待處理輸入及完成 WAV SHALL 存於使用者可寫的本機目錄，完整檔案原子發布後才能標為 done；已接受的 queued 工作 SHALL 在重啟後依原順序恢復，原本 running／cancel_requested 工作 SHALL 標為 `interrupted` 失敗並清理暫存音訊。完整 done 工作 SHALL 於重啟後核對 WAV 才維持可下載，缺失或損毀不得繼續標為 done。逾期後狀態及下載 SHALL 在 tombstone 期間回 410，之後回 404；輸入、部分與完成音訊 SHALL 依規則清理。逾期或清理後不得讓任何工作取得舊音訊。

#### Scenario: 結果逾期
- **WHEN** 完成結果超過保留期限
- **THEN** 狀態與下載端點回覆明確逾期結果，儲存內容依規則清理

#### Scenario: 取消工作
- **WHEN** 擁有者取消 queued 或 running 工作
- **THEN** queued 工作立即變 cancelled；running 工作回 202 並進入 cancel_requested，在安全邊界停止後變 cancelled，且沒有部分 WAV 可下載

#### Scenario: 重複或過晚取消
- **WHEN** 擁有者再次取消已 cancelled 工作，或取消已 done／failed／expired 工作
- **THEN** 前者回 200 且不改變結果，後者回 409 且不撤銷終態

#### Scenario: 服務重啟
- **WHEN** 服務在一件工作執行中重新啟動
- **THEN** 該工作呈現 `interrupted` 失敗，其他已持久保存的 queued 工作仍可按原順序處理，完整 done 結果經核對後仍可下載，未完成 WAV 不可下載

#### Scenario: 排隊或執行逾時
- **WHEN** 工作超過已公布的排隊或執行期限
- **THEN** 工作在安全邊界成為 failed，錯誤碼分別為 `queue_timeout` 或 `execution_timeout`，不提供部分 WAV

#### Scenario: 推論長時間阻塞
- **WHEN** 唯一推論 Worker 正在執行長時間工作，其他 queued 工作到達排隊期限或 terminal 結果到達保留期限
- **THEN** 獨立維護排程仍會處理逾時與清理，不啟動第二個推論 Worker

#### Scenario: 儲存或清理異常
- **WHEN** 週期清理或 Worker 的儲存操作發生例外
- **THEN** 內部健康狀態與受控診斷記錄異常，執行緒不無聲退出；未完成的 WAV 不得交付

#### Scenario: 持久檔案遭竄改
- **WHEN** queued 輸入或 done WAV 在重啟前，或 done WAV 在下載前，與提交時記錄的大小及雜湊不符
- **THEN** 該工作不繼續推論或交付音訊，並顯示可辨識的失敗原因

### Requirement: 併發呼叫端隔離與獨立 HTTP 驗收
系統 SHALL 對每個 Job 固定所有權，認證後才查詢／取消／下載；他人 Job 與不存在的 ID SHALL 一律回 404。整合驗收 SHALL 使用獨立於 Web UI 的 HTTP Client 行程經實際 HTTP 提交文字及 SRT、輪詢、下載並解碼 WAV，並驗證多呼叫端隔離、取消及重啟；fixture／假引擎與真實模型證據 SHALL 分開標示，不得以內部函式呼叫代替 HTTP 驗收。

#### Scenario: 跨呼叫端查詢
- **WHEN** 已認證呼叫端查詢、取消或下載另一呼叫端的 Job ID
- **THEN** 回覆與不存在的 ID 一樣為 404，工作與音訊不變

#### Scenario: 獨立客戶端下載
- **WHEN** 獨立 HTTP Client 經 loopback 完成一份文字與一份 SRT 工作
- **THEN** 它按各自 ID 取得完成狀態及可解碼 WAV，且證據標明使用假引擎還是真實模型

### Requirement: 舊本機 UI 契約保持相容
系統 SHALL 保留既有本機 Web UI 路徑、token、HTTP 回覆、單一 UI 工作槽與完整 WAV 行為；舊版無 ID `/status` 及 `/download` SHALL 只對應本機 UI 工作，不得揭露新版 API Job。兩種入口共用唯一推論 Worker，仍須能辨識容量競爭。

#### Scenario: API 與 UI 同時提交
- **WHEN** 本機 UI 與版本 API 同時提交工作
- **THEN** 推論仍序列執行，舊 `/status` 與 `/download` 不會顯示或下載 API 工作，既有 UI 操作與錯誤契約維持
