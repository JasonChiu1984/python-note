# Database Unit of Work 範例

這個範例使用 Python 標準庫 `sqlite3` 示範資料庫工程的最小可驗收邊界：

- `schema.py`：建立資料表、約束與 schema migration 記錄；由 `NoteService` 建立時執行一次，不在每次請求裡跑 DDL。
- `repository.py`：集中 SQL 與 row mapping；`mark_done()` 用 `rowcount` 回報是否真的有一筆 open 筆記被更新。
- `uow.py`：用 context manager 控制交易。`isolation_level=None` 搭配明確 `BEGIN`；寫入用 `BEGIN IMMEDIATE`，唯讀用延遲的 `BEGIN`；沒有 `commit()` 一律回滾，連線一定關閉。
- `service.py`：示範業務邏輯只依賴 Unit of Work，不直接操作 SQL。
- `tests/`：10 項測試，驗證新增、unique constraint、rollback、空白標題、讀取不排隊等寫入鎖、寫入鎖逾時、完成筆記與 schema 版本只記一次。

## 執行

```bash
PYTHONPATH=src python3 -m database_unit_of_work.demo
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## 2026-11-30 修正紀錄

- 舊版 `UnitOfWork.open()` 每次都執行 `initialize_database()`，其中的 `INSERT OR IGNORE` 會取得寫入鎖；另一個寫入交易未結束時，連唯讀的 `list_open_notes()` 也會等到逾時（預設 5 秒）再丟 `OperationalError: database is locked`，而且該連線沒有關閉。
- 舊版 `mark_done()` 對不存在的 ID 或已完成的筆記不報錯；現在由 `NoteService.complete_note()` 檢查並丟 `LookupError`。
- `__exit__` 改為 `try/finally`，回滾失敗時仍關閉連線。

這個專案刻意不引入 SQLAlchemy 或 Alembic，方便在乾淨環境驗證；正式專案可把同樣分層遷移到 SQLAlchemy session、Alembic migration 與 PostgreSQL。
