# CLI Automation Engineering Sample

這個範例示範如何用 Python 標準庫把一次性腳本整理成可交付 CLI：

- `plan`：預檢並寫入 JSON 報告，不把任何工作標成已執行
- `apply`：寫入結果報告；不帶 `--dry-run` 時模擬工作已執行，不操作設備
- `report`：讀取既有 JSON 證據，不重跑工作

清單根節點必須是 JSON 物件。`enabled` 可省略（預設為 `true`），若提供就必須是 JSON 布林值 `true` 或 `false`。型別錯誤回傳結束碼 3，不會寫入或覆蓋報告。

## 結構

```text
cli_automation_engineering/
├─ src/cli_automation_engineering/
│  ├─ __init__.py
│  ├─ cli.py
│  └─ engine.py
├─ tests/test_cli_automation_engineering.py
├─ scripts/run_cli_automation_smoke.py
└─ README.md
```

## 驗證

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 scripts/run_cli_automation_smoke.py
```
