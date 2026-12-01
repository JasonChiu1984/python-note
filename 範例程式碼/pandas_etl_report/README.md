# Pandas ETL Report 範例

這是 `python_pandas_engineering_tutorial.html` 的可對照專案。它把 Pandas 教材中的 schema、missing policy、groupby、JSON feed、quality summary 與 CLI 打包收斂成一個最小可讀範例。

## 專案重點

| 檔案 | 用途 |
| --- | --- |
| `samples/orders.csv` | 固定輸入資料，用於 CLI、wheel 與打包驗收。 |
| `src/pandas_etl_report/pipeline.py` | 純函式 ETL：讀 CSV、驗欄位、處理日期、輸出營收摘要與品質摘要。 |
| `src/pandas_etl_report/cli.py` | CLI 邊界，只負責參數、路徑與輸出。 |
| `tests/test_pipeline.py` | 驗證 schema、missing policy、重複訂單、無時區時間、quality summary 與 JSON feed（共 11 項）。 |

## 本機驗收

```bash
python -m pip install -e ".[test]"
pytest -q
pandas-etl-report samples/orders.csv --out /tmp/orders-report.json
```

預期輸出：

```text
wrote /tmp/orders-report.json
```

以 `samples/orders.csv` 實際執行，`quality` 為 `{"rows": 4, "amount_missing_ratio": 0.25, "countries": ["JP", "TW"]}`，營收為 JP 2026-05 860.0（1 筆）、TW 2026-05 1610.0（2 筆）；o-004 金額空白，不進營收。

## 交付檢查

- 必要欄位缺失時 fail fast，不允許產生錯誤報表。
- CSV 契約欄位只有空欄是缺值，不把文字 `NA` 國別碼或 `NULL` 識別碼當缺值。空白字元不會自動修剪；不同來源如另以文字表示缺值，應依欄位另訂政策。
- `order_id` 與 `created_at` 不可空白；`order_id` 不可重複。同一張訂單匯出兩次時，`sum` 會讓營收加倍，`nunique` 卻仍算 1 筆，兩個數字互相矛盾，所以在載入時直接失敗並列出 CSV 行號，不用 `drop_duplicates` 任選一列。
- `created_at` 必須帶 `Z` 或 `±HH:MM` 偏移量。沒有偏移量的本地時間會被拒絕，不默默當作 UTC（台北 6 月 1 日 00:05 若被當成 UTC 會錯歸 6 月）。通過後統一轉成 UTC datetime，以 UTC 日曆月份分組。例如 `2026-06-01T00:05:00+08:00` 歸入 UTC 5 月。
- `amount` 缺值列不進營收，品質摘要仍計算缺值比例。若只有表頭，缺值比例輸出 JSON 的 `null`，營收為空陣列。無窮大金額會使驗證失敗。
- JSON feed 欄位名稱需由測試固定，避免 dashboard 介面被破壞。
