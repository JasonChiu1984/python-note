# Workflow State Machine Engineering Sample

此範例示範 Python 專案如何把多步驟流程做成可驗證的狀態機工程邊界，涵蓋：

- state transition contract
- guard / invariant
- timeout / expiry
- compensation / rollback
- manual review、audit trail、unittest 與 smoke 驗收

## 結構

```text
workflow_state_machine_engineering/
├─ README.md
├─ scripts/
│  └─ run_workflow_state_machine_smoke.py
├─ src/
│  └─ workflow_state_machine_engineering/
│     ├─ __init__.py
│     └─ engine.py
└─ tests/
   └─ test_workflow_state_machine_engineering.py
```

## 逾時與人工接手

`timeout_step` 是轉移次數門檻，用來在單元測試中模擬期限；正式系統應改存實際期限時間，
並由排程或 worker 定期呼叫 `enforce_timeout()`。逾時後狀態為 `expired`，
只接受 `manual_review` 事件交給人工接手，其他事件丟出 `WorkflowTimeoutError`；
對已逾時的流程重複呼叫 `enforce_timeout()` 不會再新增紀錄。

## 驗證

```bash
python3 -m py_compile \
  src/workflow_state_machine_engineering/*.py \
  scripts/run_workflow_state_machine_smoke.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 scripts/run_workflow_state_machine_smoke.py
```
