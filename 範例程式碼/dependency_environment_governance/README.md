# Dependency Environment Governance Sample

此範例示範 Python 專案如何把依賴與執行環境做成可驗證的工程邊界，涵蓋：

- `venv` 與 Python runtime baseline
- `requirements.txt`、`requirements-dev.txt`、`constraints.txt` 的治理規則
- 依套件正規名稱比對 production、dev 與 constraints 的固定版本；不相符不產出成功報告
- dev 依賴引用 production requirements 的契約
- governance report、unittest 與 smoke 驗收

本示範刻意要求簡單的 `name==version` 與相同版本字串。例如 `1.0` 與 `1.0.0` 即使在 PEP 440 下可相等，這份檔案契約仍要求寫成一致；它不是 pip 解析器，不處理 extras、marker 或間接相依。

## 結構

```text
dependency_environment_governance/
├─ README.md
├─ requirements.txt
├─ requirements-dev.txt
├─ constraints.txt
├─ scripts/
│  └─ run_dependency_environment_governance_smoke.py
├─ src/
│  └─ dependency_environment_governance/
│     ├─ __init__.py
│     └─ policy.py
└─ tests/
   └─ test_dependency_environment_governance.py
```

## 驗證

```bash
python3 -m py_compile \
  src/dependency_environment_governance/*.py \
  scripts/run_dependency_environment_governance_smoke.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 scripts/run_dependency_environment_governance_smoke.py
```
