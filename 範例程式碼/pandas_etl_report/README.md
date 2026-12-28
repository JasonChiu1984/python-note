# Pandas ETL Report 範例

這是 `python_pandas_engineering_tutorial.html` 的可對照專案。它把 Pandas 教材中的 schema、missing policy、groupby、JSON feed、quality summary 與 CLI 打包收斂成一個最小可讀範例。

## 專案重點

| 檔案 | 用途 |
| --- | --- |
| `samples/orders.csv` | 固定輸入資料，用於 CLI、wheel 與打包驗收。 |
| `src/pandas_etl_report/pipeline.py` | 純函式 ETL：讀 CSV、驗欄位、處理日期、輸出營收摘要與品質摘要。 |
| `src/pandas_etl_report/cli.py` | CLI 邊界，只負責參數、路徑與輸出。 |
| `tests/test_pipeline.py` | 驗證 schema、missing policy、quality summary 與 JSON feed。 |

## 本機驗收

要重現 CPython 3.14 的回歸測試，請在範例目錄建立獨立的虛擬環境並使用鎖定依賴：

```bash
python3.14 -m venv /tmp/pandas-etl-tests
/tmp/pandas-etl-tests/bin/python -m pip install -r ../requirements-data-test-py314.txt
PYTHONPATH=src /tmp/pandas-etl-tests/bin/python -m pytest -q tests
```

安裝套件與執行 CLI 示範：

```bash
python -m pip install -e ".[test]"
python -m pytest -q
pandas-etl-report samples/orders.csv --out /tmp/orders-report.json
```

預期輸出：

```text
wrote /tmp/orders-report.json
```

## 交付檢查

- 必要欄位缺失時 fail fast，不允許產生錯誤報表。
- 讀取資料前先檢查 CSV 原始表頭。欄名不可重複，避免 Pandas 將第二個 `amount` 改名成 `amount.1` 後，報表無聲地只使用其中一欄。欄名不重複的額外欄位仍可保留。
- 每筆資料的欄位數須和原始表頭一致。多欄不當成隱含索引，少欄不自動補空值。最後一欄明確留空須保留末尾逗號；資料筆次不計表頭、純空白行或引號內的換行。
- CSV 契約欄位只有空欄是缺值，不把文字 `NA` 國別碼或 `NULL` 識別碼當缺值。空白字元不會自動修剪；不同來源如另以文字表示缺值，應依欄位另訂政策。
- 此範例以一筆資料代表一張訂單：`order_id` 不得重複，不接受空欄或純空白；其他識別碼照原樣保留。若資料是訂單明細，須先定義明細鍵，不可直接套用此規則。
- 重複、空白訂單 ID 及缺時區偏移的錯誤回報從 1 開始的解析資料筆次，不計表頭或跳過的空白行，不是文字編輯器的實體行號。
- `created_at` 須帶 `Z` 或數值 UTC 偏移量，再統一轉成 UTC datetime，以 UTC 日曆月份分組。例如台北 6 月 1 日 00:05 歸入 UTC 5 月。
- `amount` 缺值列不進營收，品質摘要仍計算缺值比例。若只有表頭，缺值比例輸出 JSON 的 `null`，營收為空陣列。無窮大金額會使驗證失敗。
- JSON feed 欄位名稱需由測試固定，避免 dashboard 介面被破壞。
