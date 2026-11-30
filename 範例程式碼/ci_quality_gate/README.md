# CI Quality Gate Sample

這個範例示範如何用 Python 標準庫建立可本機執行的 CI/CD 品質閘門。它不是取代 ruff、pytest、coverage 或 GitHub Actions，而是先把 gate contract 建清楚，讓學生理解每一個檢查為什麼存在。

## Architecture

```text
source tree
  -> py_compile
  -> unittest
  -> coverage policy model
  -> runtime matrix policy
  -> workflow contract check
  -> release evidence
```

## Setup

```bash
cd 範例程式碼/ci_quality_gate
python3 -m py_compile src/ci_quality_gate/*.py scripts/run_ci_gate.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/run_ci_gate.py
```

## Configuration

| 設定 | 預設值 | 用途 |
|---|---|---|
| stable runtime | 3.14 | production blocking lane（部署基準） |
| latest runtime | 3.15 | 已正式發布（2026-10-09）且宣稱支援，同樣 blocking |
| preview runtime | 3.16-dev | 下一版預發布（alpha），non-blocking 預警 |
| coverage floor | 80 | release gate threshold |
| workflow path | `.github/workflows/python-ci.yml` | CI contract |

## Verification

成功時會輸出：

```text
ci quality gate passed: compile + tests + coverage + matrix + workflow
```

## Troubleshooting

| 問題 | 處理方式 |
|---|---|
| `ModuleNotFoundError` | 使用 `PYTHONPATH=src` 或直接執行 `scripts/run_ci_gate.py` |
| workflow check 失敗 | 確認 `.github/workflows/python-ci.yml` 內含 3.14、3.15、3.16-dev、test、compile |
| coverage policy 失敗 | 調整測試覆蓋或降低示範門檻，但 release 前需記錄原因 |

## Best Practices

- 本機 gate 與 CI gate 使用同一組命令。
- preview lane（尚未正式發布的版本）不應阻擋正式 release，但要產生相容性預警。
- 某個版本正式發布後，要把它從 preview lane 移到 blocking lane，preview lane 換成下一版；否則「宣稱支援」的版本其實沒有被擋關。
- release evidence 應包含版本、runtime、command、status 與失敗原因。
