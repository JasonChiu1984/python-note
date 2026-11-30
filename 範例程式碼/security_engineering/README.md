# Security Engineering 範例專案

這個範例示範不依賴外部服務時，如何先用 Python 標準庫建立安全工程 baseline：

- PBKDF2 password hashing（驗證時拒絕迭代數低於下限或超過上限的紀錄；`needs_rehash()` 支援登入成功後升級）
- constant-time token comparison
- deny-by-default RBAC policy（權限內容凍結，執行期無法自行加權限）
- input validation and safe error response（任何錯誤形狀都回 `ValidationError`，不變成 500）
- redacted audit log（`access_token`、`client_secret`、巢狀 `headers.Authorization` 也會遮罩）
- simple rate limiter（`prune()` 清掉過期的 key，避免偽造帳號名稱撐爆記憶體）
- dependency manifest gate（版本必須是確切版本、hash 必須是 `sha256:` 加 64 個十六進位字元、不可重複、不可為空）

## Setup

```bash
cd 範例程式碼/security_engineering
PYTHONPATH=src python3 -m security_engineering.demo
```

## Verification

```bash
python3 -m py_compile src/security_engineering/*.py tests/*.py scripts/run_security_smoke.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/run_security_smoke.py
```

## Troubleshooting

| 問題 | 處理方式 |
|---|---|
| `ModuleNotFoundError` | 確認已設定 `PYTHONPATH=src`，或從專案根目錄執行 script |
| password verify failed | 確認 demo 使用同一組 encoded hash 與原始測試密碼 |
| policy denied | 檢查 role、action、resource 是否存在於 `RolePolicy` |
| manifest gate failed | 看 `missing_or_invalid`（版本是範圍或 hash 格式不對）與 `duplicates`（同名套件，名稱比對忽略大小寫與 `-_.`） |
| 舊密碼驗證失敗 | 紀錄的迭代數低於 100,000 或超過 5,000,000 時一律拒絕；請重設密碼，不要放寬下限 |
