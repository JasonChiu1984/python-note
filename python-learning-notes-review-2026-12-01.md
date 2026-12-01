# Python 學習筆記校閱報告

2026 年 12 月 1 日（台北）

本輪校閱以本機教材為準，檢查首頁學習路線、課程進度、Python 3.11–3.15 下載包、工程範例，以及物件導向講義。下方保留原始重現紀錄，修訂結果見本節。

## 四頁內嵌範例同步

以 GitHub `main` 的 `82536c6` 為基準。三個範例專案已有 `b4e5f25` 的較新實作，這次將課程內的程式碼清單同步到該實作。工業閘道的程式碼已與專案一致，手寫說明移到同一小節的自動產生區塊外。四頁以外的教材內容和範例原始碼均與整合基準一致。

| 頁面 | 核對與修訂 |
| --- | --- |
| [資料庫工程](python_database_engineering_tutorial.html) | 同步 service、Unit of Work 及測試，保留 WAL、明確的寫入交易、唯讀查詢與連線清理。Chrome 核對 7 份內嵌程式碼。 |
| [工業資料閘道](python_industrial_data_gateway_tutorial.html) | 完整保留整輪耗時、FC03 資料年齡和 BACnet 品質欄位的說明，並保留新版心跳恢復條件。Chrome 核對 5 份內嵌程式碼。 |
| [發布工程](python_packaging_release_engineering_tutorial.html) | 同步較新的 Cython 核心，包含 `nogil`、輸入與溢位檢查、唯讀緩衝區。Chrome 核對 13 份內嵌程式碼。 |
| [測試工程](python_testing_engineering_tutorial.html) | 同步訂單請求指紋、冪等鍵衝突例外與測試，涵蓋相同請求重送和不同請求衝突。Chrome 核對 8 份內嵌程式碼。 |

全站內嵌原始碼同步、教材目錄與六套 ZIP 檢查通過。273 項測試、22 項子測試與 13 項心跳自測通過。另在 macOS arm64、CPython 3.14.7、Cython 3.3.2 編譯並執行擴充範例，驗證一般輸入、負數、溢位防護與唯讀緩衝區。

## GitHub Pages 部署與線上重驗

GitHub Pages 部署提交為 `40fe61e8348eaf9357130afcd29dcb6dd3cfb1d6`，於 2026 年 12 月 1 日 12:21:12（台北時間）成功完成。線上重驗結束時，GitHub `main` 指向同一提交。［[GitHub Actions 部署紀錄](https://github.com/JasonChiu1984/python-note/actions/runs/46575018141)］

用 Chrome 直接開啟四個 GitHub Pages 頁面，確認 HTTP 回應均為 200，線上 HTML 與部署提交的檔案逐位元組一致。逐份點開再收合程式碼，並將瀏覽器顯示的內容與 GitHub `main` 上對應的原始碼逐字比對。

| 線上教材 | 可展開與收合 | 與 GitHub 原始碼一致 |
| --- | ---: | ---: |
| [資料庫工程](https://jasonchiu1984.github.io/python-note/python_database_engineering_tutorial.html) | 7/7 | 7/7 |
| [工業資料閘道](https://jasonchiu1984.github.io/python-note/python_industrial_data_gateway_tutorial.html) | 5/5 | 5/5 |
| [發布工程](https://jasonchiu1984.github.io/python-note/python_packaging_release_engineering_tutorial.html) | 13/13 | 13/13 |
| [測試工程](https://jasonchiu1984.github.io/python-note/python_testing_engineering_tutorial.html) | 8/8 | 8/8 |
| 合計 | 33/33 | 33/33 |

四頁在上述操作期間均無 JavaScript 頁面例外。

### 首頁報告入口重驗

GitHub Pages 於 2026 年 12 月 1 日 12:56:14（台北時間）成功部署 `c691e468adcb37de5330c03ca436dcfd91557e39`。已用 Chrome 從線上首頁點選「閱讀 12 月 1 日校閱與重驗報告」，確認開啟 HTML 報告，部署與線上重驗段落可見，合計列的「可展開與收合」及「與 GitHub 原始碼一致」兩欄皆顯示 **33/33**。實際點開該段落的四個教材連結和 `40fe61e` 的部署紀錄，五個目的頁均回傳 HTTP 200。［[首頁入口修正的部署紀錄](https://github.com/JasonChiu1984/python-note/actions/runs/46579233321) · [線上 HTML 報告](https://jasonchiu1984.github.io/python-note/python-learning-notes-review-2026-12-01.html)］

### 校閱報告更新後重驗

GitHub Pages 於 2026 年 12 月 1 日 12:59:11（台北時間）成功部署 `b57273a1fdd3ee872d67dde6a60b5702926cac6c`。［[GitHub Actions 部署紀錄](https://github.com/JasonChiu1984/python-note/actions/runs/46579573041)］

- 用 Chrome 從線上首頁點入 HTML 報告，確認上方 `c691e46` 的部署及首頁重驗紀錄可見，合計列兩欄皆為 **33/33**。實際點開四個教材連結及 `40fe61e` 的部署紀錄，五個目的頁均回傳 HTTP 200。另確認 `c691e46` 的部署紀錄連結可開啟。
- 「P2｜四門專題的下載檔案缺失」已顯示為「已修復」。五個檔案與 GitHub 原檔核對一致的紀錄、完整檔名及 **24 項自測通過**的結果均可見。

## GitHub 副本整合與重驗

整合基準為 GitHub `main` 的 `5a6dd60`。此版已包含心跳監測與服務健康檢查更新，以及七門課的正確總數、能源導覽、下載檔、平行通道本機樣式與新版 Release Note。佇列採用監督式關閉，非預期例外會回報呼叫端並終止批次。以下結果對應 Git 副本。

| 項目 | Git 副本重驗 |
| --- | --- |
| 非同步佇列 | 一個 worker 處理兩筆工作時，第一筆的 `ValueError` 會傳給呼叫端，佇列清空且 worker 結束。另驗證呼叫端取消會等待 worker 清理。Python 3.11.17、3.14.7、3.15.2 各通過 12 項非同步測試與 smoke test。 |
| 進度 | 目錄驗證新增七門課的課內項目數、首頁程式設定及靜態文字比對。Chrome 實際標記所有項目後，七門課均顯示完整進度。 |
| 導覽及離線 | 3.12 中文指南明確指定 3.15 中文模式，保留既有 GitHub Pages 路徑。更新 3.12 ZIP 的該份 HTML，六個 ZIP 皆通過原始檔一致性及離線連結檢查。Chrome 在本機驗證中英文目標、四個能源導覽連結，以及平行通道在阻擋外部請求時的版面與控制。 |
| SVG | 入門、中級與高階分別有 30、18、100 個唯一的 marker，箭頭皆解析到所屬 SVG 中的 marker。 |
| 測試 | Git 副本根目錄與範例專案共 273 項測試及 22 項子測試通過，心跳監測範例另有 11 項自測通過。已核對非同步課程的內嵌程式碼。資料庫、工業閘道、發布與測試工程四頁的內嵌程式碼差異在整合前即存在。 |

## 原筆記目錄的修訂與重驗結果

| 項目 | 修訂後的驗證 |
| --- | --- |
| 非同步佇列 | 單筆 handler 拋出未預期例外時，結果保留例外類型與訊息，後續工作繼續執行。重跑原本的一個 worker、兩筆工作情境，結果依序為 `failed` 和 `succeeded`。另驗證 handler 自行取消、呼叫端取消清理、已開始的提交和多次關閉。Python 3.11.17、3.14.7、3.15.2 各通過 9 項非同步測試。 |
| 首頁進度 | 在 Chrome 把七門課全部標記完成。中級為 39/39，工業資料閘道、工業協定比較各 36/36，另外四門各 34/34。目錄驗證工具會從這七份課程取出實際項目數，核對首頁的靜態文字和程式設定。Chrome 另核對首頁全部 30 門的總數。 |
| 缺檔與導覽 | 從 GitHub `aeb7e79` 補回五個檔案，下載均回傳 HTTP 200。Chrome 驗證四個能源頁能返回並展開首頁的能源專題，也實際點選 3.12 中英文的 3.15 延伸閱讀。已更新 3.12 ZIP，五套 ZIP 重新下載並逐檔核對。 |
| 平行通道與 SVG | 平行通道改用本機樣式。Chrome 阻擋外部請求時，以本機 HTTP 與 `file://` 在 1440 px 和 390 px 驗證顯示、模式切換和步驟按鈕。入門、中級、高階圖解分別有 30、18、100 個唯一的 SVG marker，箭頭引用均在同一張圖內解析。 |
| 歷史 Release Note | 頁籤與內文標題已標明 2026 年 5 月歷史資料，並連往教材首頁的版本路線圖。 |
| 版本教材 | Python 3.11–3.15 五套教材共 23 支 Python 範例重跑通過，3.15.2 自由執行緒版的並行範例另行通過。 |
| 全體回歸 | 工程範例 137 項測試與 3 項子測試通過，21 支獨立實驗共 104 項測試通過。Chrome 載入 63 個 HTML，檢查 1,987 筆本機連結與資源引用，未發現失效連結、重複 ID 或頁面 JavaScript 例外。 |

## 修訂前的重現紀錄

### P2｜非同步工作佇列在 worker 異常退出時卡住

設一個 worker、容量為 2 的佇列，提交兩筆工作。第一筆 handler 拋出 `ValueError`，worker 隨即退出。第二筆留在佇列，`close()` 卡在 `Queue.join()`，因此後面的 `gather()` 無法取回原始例外。本機用外層 0.3 秒的 `asyncio.wait_for()` 重現，呼叫端只收到 `TimeoutError`，事件迴圈另外記錄 `Task exception was never retrieved`。

應定義未預期的 handler 例外是單筆失敗或整批失敗。以同一組兩筆工作驗收，確認第二筆有結果或有明確的取消狀態、原始例外有紀錄，且關閉流程可在期限內結束。［[範例程式碼](範例程式碼/async_concurrency_engineering/src/async_concurrency_engineering/pipeline.py#L93) · [Python Queue.join()](https://docs.python.org/3.15/library/asyncio-queue.html#asyncio.Queue.join)］

### P2｜四門專題的下載檔案缺失（已修復）

初次校閱時，本機缺少下列五個檔案。已從 GitHub 補回，並在重驗時與 `c691e46` 的 GitHub 原檔逐位元組核對，五個線上下載連結均回傳 HTTP 200。四支 Python 範例共 **24 項自測通過**，其中交流電力 3 項、流量計 9 項、工業乙太網路速度 4 項、台灣電費 8 項。另確認 draw.io 圖檔含「計算流程」與「資料架構」兩頁。

| 教材 | 已補回並核對的檔案 |
| --- | --- |
| [交流電力與相角](python_ac_power_calculation_tutorial.html#lab) | `python_ac_power_calculation_lab.py` |
| [流量計計算](python_flowmeter_calculation_tutorial.html) | `python_flowmeter_calculation_lab.py` |
| [工業乙太網路速度](python_industrial_ethernet_speed_tutorial.html#lab) | `python_industrial_ethernet_speed_lab.py` |
| [台灣電費計算](python_taiwan_electricity_billing_tutorial.html#download) | `python_taiwan_electricity_billing_lab.py`、`python_taiwan_electricity_billing.drawio` |

### P2｜首頁有七門課的進度總數與課內不符

用 Chrome 逐張標記完成後返回首頁。中級課程完成時仍少一項，另六門課顯示超額。首頁把總數寫在 `showProgress()` 呼叫內，現有目錄檢查只確認進度欄位有對應的註冊。應讓首頁與各課程使用同一份總數，並將勾完全部課程的檢查納入驗收。［[首頁進度設定](index.html#intermediateProgress) · [目錄檢查程式](scripts/validate_tutorial_catalog.py)］

| 課程 | 全部標記完成時，首頁顯示 |
| --- | --- |
| 中級工程 | 39 / 40 |
| 工業資料閘道、工業協定比較 | 各 36 / 32 |
| 事件驅動、設定治理、資料演進、依賴與環境治理 | 各 34 / 32 |

### P3｜跨版本教材與能源專題的導覽失效

- Python 3.12 英文教程的 3.15 英文延伸閱讀指向不存在的 `python-315-complete-guide.en.html`。3.15 的英文入口使用同一份 HTML，網址加 `?lang=en`。［[3.12 英文教程](python-312-learning-kit/python-312-complete-guide.en.html) · [3.15 英文入口](python-315-learning-kit/python-315-complete-guide.html?lang=en)］
- 工廠能效、ISO 50001、碳排與水泵課程連回 `index.html#facility-metrics`，但首頁的「機房、空調與能源」區沒有這個 ID。驗收時也要確認返回首頁後，折疊區塊會展開。［[首頁](index.html#recent-topics-title) · [工廠能效](python_factory_energy_metrics_tutorial.html) · [ISO 50001](python_iso50001_energy_reporting_tutorial.html) · [碳排](python_carbon_emissions_calculation_tutorial.html) · [水泵](python_water_pump_calculation_tutorial.html)］

### P3｜外部樣式載入失敗時，平行通道頁產生 JavaScript 例外

Chrome 阻擋外部 HTTP 請求時，平行通道頁執行 `tailwind.config` 會出現 `ReferenceError: tailwind is not defined`。其他腳本仍能載入。首頁已揭露該專題的外部樣式依賴，可比照物件導向互動頁檢查 `window.tailwind` 是否存在，並驗證樣式載入失敗時仍能閱讀。［[平行通道頁](python_3_15.html) · [物件導向實驗室](python_3_15_oop_classes.html)］

### P3｜部分圖解重複使用 SVG marker ID

Chrome 渲染後，入門頁有 1 組、中級有 5 組、高階有 21 組重複 ID。相同類型的圖解共用 `arrow-${type}`，造成同頁的 `url(#…)` 指向重複名稱。本輪未觀察到箭頭錯色或消失。圖解 ID 可加上各卡片的穩定識別值，並檢查渲染後的 DOM。［[入門](python_beginner_interactive_tutorial.html) · [中級](python_intermediate_engineering_tutorial.html) · [高階](python_advanced_engineering_cases.html)］

## 教材現況

- 初級、物件導向、工程主題、版本遷移的順序適合分段學習。物件導向 C09 與 11 頁圖文講義的名稱查找、方法綁定、MRO、迭代器和產生器範例相符。實跑 `classes_lab.py` 和 `python -m hvac_monitor`，MRO、門檻判斷與最近兩筆讀值等輸出與講義一致。［[C09](python-315-learning-kit/python-315-complete-guide.html?lang=zh-Hant#section-12) · [圖文講義](Python_OOP_Structure_Illustrated_zhTW.pdf) · [Python Classes](https://docs.python.org/3.15/tutorial/classes.html)］
- 截至本輪，官方下載列表中 3.15、3.14、3.13 的最新修補版為 3.15.2、3.14.10、3.13.18。3.15／3.14 為一般錯誤修正階段，3.13–3.11 為安全維護，3.10 已停止支援。首頁維護狀態相符。首頁對 3.16 正式版的預計日期 2027-10-05 與 PEP 826 一致，Developer’s Guide 的彙總表則列 2027-10-06。首頁已將舊 Release Note 標成 2026 年 5 月歷史資料，舊頁自身的標題仍寫「目前版本」。［[官方下載](https://www.python.org/downloads/) · [支援狀態](https://devguide.python.org/versions/) · [PEP 826](https://peps.python.org/pep-0826/) · [歷史 Release Note](PythonReleaseNote/index.html)］

## 修訂前的驗證基準

| 範圍 | 結果 |
| --- | --- |
| Python 3.11.17、3.12.13 | 每套 5 支範例皆執行成功，含核心練習、邊界檢查、並行與 8 筆 HVAC 模擬資料。 |
| Python 3.13.15、3.14.7 | 每套 4 支範例皆執行成功。核心語法各 33 項，新功能各 7／6 組，並行各 3 組。每版 30 個 Markdown Python 區塊通過語法編譯。 |
| Python 3.15.2 | 官方 macOS 套件的 SHA-256 相符。一般版 5 支範例通過，含 33 項核心語法、16 組新功能、OOP 與 HVAC 模擬。一般版與自由執行緒版各通過 6 組並行功能驗證，執行前後的 GIL 狀態各維持開啟、關閉。46 個 Markdown Python 區塊通過語法編譯。 |
| 工程專案與獨立實驗 | CPython 3.14.7 下，工程專案 133 個測試及 3 個子測試通過，17 支獨立實驗的 80 個 unittest 通過。非同步 worker 異常退出另行重現，現有測試未覆蓋。 |
| 下載與網頁 | Chrome 載入 63 個 HTML，查到 6 組頁面／檔案及 4 組頁面／錨點失效。首頁 5 套 ZIP 可下載、可解壓、逐檔比對相符，3.13–3.15 共 57 筆 SHA-256 相符。首頁目錄與內嵌範例同步檢查通過。 |
| 雙語與圖文 | 在 Chrome 1440 px、390 px 與本機 HTTP、`file://` 組合驗證 3.15 C09 雙語切換、章節定位和程式碼保留。在暫存目錄重建 812 筆翻譯和 2 張英文圖，HTML 位元組一致。物件導向 PDF 共 11 頁已渲染核對。 |

環境為 macOS arm64。未逐卡執行所有互動課程，也未重測 Windows、Linux、實體設備、效能基準、所有外部連結或簡報圖檔。
