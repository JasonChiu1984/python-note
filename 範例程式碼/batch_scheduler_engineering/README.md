# Batch Scheduler Engineering Sample

此範例示範 Python 專案如何把批次與排程工作做成可驗證的工程邊界，涵蓋：

- job contract
- lease / worker ownership
- checkpoint / resume
- retry budget / dead-letter
- backfill evidence、unittest 與 smoke 驗收

## 結構

```text
batch_scheduler_engineering/
├─ README.md
├─ scripts/
│  └─ run_batch_scheduler_smoke.py
├─ src/
│  └─ batch_scheduler_engineering/
│     ├─ __init__.py
│     └─ runner.py
└─ tests/
   └─ test_batch_scheduler_engineering.py
```

## 嘗試次數含第一次執行

`max_attempts` 接受大於等於 1 的整數，不接受布林值、浮點數或數字字串。`1` 代表只執行一次、不重試；`3` 代表首次執行加上最多兩次重試。設定錯誤時，在取得租約或呼叫 handler 之前拋出 `ValueError`，例行與回補皆適用。這是次數上限，不是執行時間上限。

## 工作租約不可重入

租約以工作名稱為範圍，只要有一輪還在執行，就拒絕再次取得；即使兩輪的 worker ID 相同也不例外。否則內層執行可提前釋放租約，外層結束還可能把續跑游標寫回較舊的位置。此記憶體範例只示範同一個 runner 的重入防護，不提供跨執行緒、跨程序或跨機器的鎖定。

## 例行進度與回補分開

續跑游標以 `(job.name, checkpoint_key)` 識別。不同工作可各自使用 `daily`，不會因另一個工作已推進游標而跳過資料；同名工作也可用不同鍵區分資料流。租約仍以工作名稱管理。

輸入 ID 須為非負整數，且嚴格遞增、不重複。可以跳號，但上游必須保證已提交的游標以下不會再出現新的例行工作；晚到項目應走回補。runner 會固定本次輸入並在呼叫任何 handler 前驗完；亂序或重複不會寫入部分結果，也不會推動游標。

`backfill_from=None` 表示依例行游標續跑。回補下限只接受非負整數：`0` 明確重跑本次提供的整批資料，正整數則包含該 ID。回補的上界由呼叫端先裁切輸入。NaN、無限值、負數、布林值、浮點數與字串會在取得租約或呼叫 handler 前被拒絕。

`last_checkpoint` 只記錄例行作業的續跑游標。指定 `backfill_from` 時，
用呼叫端提供的範圍回補，成功項目只記在本次報告的 `last_replayed_item`；
沒有成功項目時為 `None`。回補不回退也不推進例行游標。
若回補超過例行進度，下一次例行執行仍會處理那些項目，寫入端須保持冪等。

## 本次失敗與累計紀錄

執行報告與每筆最終失敗都列出 `checkpoint_key`。交接時以工作名稱、游標鍵與項目 ID 找到資料流，例如同名工作下的 `north/5` 與 `south/5` 是兩筆不同的失敗。這組欄位用來定位項目，不是執行次數的唯一識別碼，也不改變租約或續跑邏輯。

`dead_letter_count` 與 `dead_letters` 只列本次執行最終失敗的項目，成功或未處理任何項目的執行回傳空清單。`runner.dead_letters()` 另外提供此 runner 生命週期內的累計快照；這是記憶體範例，不是持久化的失敗佇列。

## 驗證

快速驗證會核對實際處理順序、重試、最終失敗與回補後的例行游標；租約重入另由單元測試驗證。

```bash
python3 -m py_compile \
  src/batch_scheduler_engineering/*.py \
  scripts/run_batch_scheduler_smoke.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 scripts/run_batch_scheduler_smoke.py
```
