# CI Quality Gate Sample

這個範例以 Python 標準庫示範 CI 品質閘門，也支援使用 coverage.py 執行實測覆蓋率檢查。

## Architecture

```text
source tree
  -> py_compile
  -> unittest
  -> demonstration model or measured line coverage
  -> tutorial workflow contract check
  -> per-run evidence and SHA-256 manifest
```

## Setup

```bash
cd 範例程式碼/ci_quality_gate
python3 -m py_compile src/ci_quality_gate/*.py scripts/run_ci_gate.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/run_ci_gate.py
```

在獨立虛擬環境安裝 `requirements-ci.txt` 後，執行實測模式：

```bash
python3 -m pip install -r requirements-ci.txt
python3 scripts/run_ci_gate.py --measure-coverage
```

根目錄的 `.github/workflows/python-tutorial.yml` 從儲存庫執行實測模式並上傳逐輪證據。此目錄的 `.github/workflows/python-ci.yml` 是將範例獨立放在儲存庫根目錄時的模板。

## Configuration

| 設定 | 預設值 | 用途 |
|---|---|---|
| 必要測試線 | 3.14 | GitHub Actions 品質閘門 |
| 相容性測試線 | 3.15 | 收集相容性結果，可允許失敗 |
| coverage floor | 80 | release gate threshold |
| workflow path | `.github/workflows/python-ci.yml` | CI contract |

## Verification

每輪將結果寫入 `ci-runs/<run-id>/ci_gate_evidence.json`，並在 `manifest.json` 提供 SHA-256。實測模式另存 `coverage.json`。根目錄的 `ci_gate_evidence.json` 是最近一次寫出的副本。證據會標示實際 Git HEAD、工作樹是否有本機差異，以及是否使用覆蓋率模型。

回傳碼 0 代表通過，1 代表品質檢查失敗，124 代表測試或覆蓋率子行程逾時，130 代表使用者中斷。可用 `--output-dir` 指定有寫入權限的證據目錄，並以 `--timeout` 設定子行程時限。

## Troubleshooting

| 問題 | 處理方式 |
|---|---|
| `ModuleNotFoundError` | 檢查 `src/ci_quality_gate` 是否存在，再查看該輪證據的 `stage` |
| workflow check 失敗 | 核對模板中的觸發條件、3.14／3.15 矩陣與檢查步驟 |
| measured coverage 失敗 | 查看 `coverage.json` 中的未覆蓋行數，補齊對應行為的測試 |

## Best Practices

- 本機 gate 與 CI gate 使用同一組命令。
- 將相容性測試線的結果納入升級待辦，再依專案支援政策決定何時改成必要門檻。
- release evidence 應包含版本、runtime、command、status 與失敗原因。
