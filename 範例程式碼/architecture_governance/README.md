# Architecture Governance Sample

此範例示範 Python 專案如何把架構治理做成可驗證的工程邊界，涵蓋：

- `ADR` 決策紀錄
- module ownership
- import boundary rule
- deprecation policy 與 sunset date（過了 sunset date 而模組仍在時，閘道失敗）
- governance report、unittest 與 smoke 驗收

## 結構

```text
architecture_governance/
├─ README.md
├─ architecture_decisions.md
├─ module_ownership.json
├─ import_rules.json
├─ deprecations.json
├─ scripts/
│  └─ run_architecture_governance_smoke.py
├─ src/
│  └─ architecture_governance/
│     ├─ __init__.py
│     └─ policy.py
└─ tests/
   └─ test_architecture_governance.py
```

## 驗證

```bash
python3 -m py_compile \
  src/architecture_governance/*.py \
  scripts/run_architecture_governance_smoke.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 scripts/run_architecture_governance_smoke.py
```

`--as-of YYYY-MM-DD` 可指定檢查日期（預設今天），例如確認 sunset 到期後閘道會失敗：

```bash
PYTHONPATH=src python3 scripts/run_architecture_governance_smoke.py --as-of 2027-04-01
# architecture governance failed: Deprecation legacy_gateway.run is past sunset_date 2027-03-31 by 1 days and legacy_gateway is still present
# 結束碼 1，且不會覆寫既有報告
```

## 檢查項目

| 檔案 | 檢查 |
|---|---|
| `architecture_decisions.md` | 每個 ADR 的 context、decision、tradeoff、replacement_trigger 都要有內容（空白也算缺） |
| `module_ownership.json` | 模組圖中每個模組都有非空 owner；不認得的模組名稱視為過期紀錄 |
| `import_rules.json` | 每個模組都要有規則（沒寫不等於「不可匯入」）；規則中的模組名稱必須存在；不可允許循環依賴 |
| `deprecations.json` | 要有 replacement 與 ISO 格式 sunset_date；過期且模組仍在模組圖中即失敗 |

模組圖（`DEFAULT_MODULE_DEPENDENCIES`）是教學用的虛擬依賴；實際專案應掃描原始碼取得，例如本頁延伸學習的 ast 檢查器。

`sunset_date` 原為 2026-08-31。舊版檢查只看欄位有沒有填，日期過了報告仍顯示通過；ADR-003 記錄了延期與新的期限。
