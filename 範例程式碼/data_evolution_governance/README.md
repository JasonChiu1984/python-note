# Data Evolution Governance Sample

這個範例示範 Python 專案如何用標準庫做資料演進治理：

- schema version manifest
- v1 -> v2 相容讀取
- expand / contract discipline
- backfill checkpoint / resume
- drift preflight
- rollback read 驗證
- migration report evidence

## 回填規則（2026-11-30 修正）

- `backfill_records()` 回傳的 output 與輸入等長、同順序；`stop_after` 提前結束時，未處理的資料原樣附在後面，續跑直接把上一輪 output 傳回即可。
- 缺少或無法轉成正整數的 `record_id` 計入 `drifted`，不會被當成 id 0 跳過，也不會讓整批中斷。
- 轉換失敗的 id 記在 `Checkpoint.drifted_ids`，續跑時重試並重新計入 `drifted`；修好資料後才會移出清單。
- 已是 v2 的資料計入 `already_current`，不算 `upgraded`。
- `rollback_validated` 比對舊版 reader 讀回的 level、record_id、device_id、value；本輪沒有轉換任何資料時為 `False`（沒有證據）。
- 報告的 `contract_ready` = rollback 驗證通過、`drifted == 0` 且預檢無問題；summary 是單輪數字，不是累計。

## 執行

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 scripts/run_data_evolution_smoke.py
```
