# Database Unit of Work 範例

這個範例使用 Python 標準庫 `sqlite3` 示範資料庫工程的最小可驗收邊界：

- `schema.py`：建立資料表、約束與 schema migration 記錄。
- `repository.py`：集中 SQL 與 row mapping。
- `uow.py`：用 context manager 控制 commit / rollback。
- `service.py`：示範業務邏輯只依賴 Unit of Work，不直接操作 SQL。
- `tests/`：驗證新增、唯一約束、回滾、鎖等待與唯讀行為。

`timeout` 是單一連線等待 SQLite 鎖的秒數，不是整筆請求的截止時間。WAL 模式在初始化時設定，不在每筆交易重設。唯讀連線透過 URI 的 `mode=ro` 開啟既有資料庫，資料庫本身會在執行寫入 SQL 時拒絕；既有 WAL 資料庫的唯讀開啟仍受 `-wal`／`-shm` 檔案與目錄權限限制。

每個 `with` 區塊只管理一筆交易。`commit()` 成功或呼叫 `rollback()` 後就關閉連線，之前取得的 Repository 也不能再使用；要繼續讀寫，請開新區塊。提交後才發生的例外，不會撤銷已提交的寫入。

## 執行

```bash
PYTHONPATH=src python3 -m database_unit_of_work.demo
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

這個專案刻意不引入 SQLAlchemy 或 Alembic，方便在乾淨環境驗證；正式專案可把同樣分層遷移到 SQLAlchemy session、Alembic migration 與 PostgreSQL。
