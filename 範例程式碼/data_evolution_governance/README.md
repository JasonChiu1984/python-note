# Data Evolution Governance Sample

這個範例示範 Python 專案如何用標準庫做資料演進治理：

- schema version manifest
- v1 -> v2 相容讀取
- expand / contract discipline
- backfill checkpoint / resume
- drift preflight
- rollback read 驗證
- migration report evidence

本範例的 `rollback_validated` 只代表：本次輸出至少有一筆 v2、未發現漂移，且 v2 可經 `LegacyReader` 轉成對應的 v1 欄位與值。空批次、只有 v1、格式漂移或值不符均不算通過。這是範例轉接器的讀取驗證，不代表已還原資料庫或用實際舊版服務驗證。

## 執行

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 scripts/run_data_evolution_smoke.py
```
