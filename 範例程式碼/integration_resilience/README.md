# Integration Resilience Sample

這個範例示範如何用 Python 標準庫建立外部 API / gateway client 的整合韌性流程。情境是 Python service 呼叫外部設備 API、工業閘道或雲端服務時，必須明確處理 timeout、retry、idempotency、rate limit、circuit breaker、response schema validation 與 release evidence。

## Architecture

```text
business request
  -> retry / timeout policy
  -> idempotency decision
  -> rate limit check
  -> circuit breaker
  -> transport Protocol
  -> response schema validation
  -> integration evidence report
```

## Setup

```bash
cd 範例程式碼/integration_resilience
python3 -m py_compile src/integration_resilience/*.py scripts/run_integration_resilience_smoke.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/run_integration_resilience_smoke.py
```

## Configuration

| 設定 | 預設值 | 用途 |
|---|---:|---|
| `timeout_seconds` | `2.0` | 單次外部呼叫逾時預算；必須是大於 0 的有限數字（NaN、0 會拋 `ValueError`） |
| `RetryPolicy.max_attempts` | `3` | 含首次呼叫的最大嘗試次數；必須是正整數 |
| `RetryPolicy.backoff_seconds` | `0.2` | retry backoff 基準，第 n 次重試前等待 `backoff_seconds × n` |
| `CircuitBreaker.failure_threshold` | `2` | 連續可用性失敗（5xx、408、`TimeoutError`／`ConnectionError`、schema error）幾次後開路；400／404／422 與 429 不計入 |
| `CircuitBreaker.reset_timeout_seconds` | `30` | 開路後冷卻秒數；期滿放行一次試探（half_open），成功回 closed，失敗重新 open 並重算冷卻 |
| `FixedWindowRateLimiter.limit` | 必填（例如 `60`） | 每個 `window_seconds`（預設 60）內允許的下游嘗試數；重試也會消耗配額 |

## Verification

成功時會輸出：

```text
integration resilience smoke passed: retry + idempotency + circuit + schema + evidence
```

## Troubleshooting

| 問題 | 處理方式 |
|---|---|
| POST 被拒絕重試 | 補上 idempotency key，或把 request 改成不可重試 |
| circuit breaker 提早開啟 | 檢查外部服務 5xx / timeout 是否連續發生；呼叫端送錯參數造成的 4xx 不會計入 |
| circuit breaker 一直不恢復 | 看 `breaker.state` 與 `opened_at`；冷卻期內的呼叫都會被擋，期滿後第一個呼叫是試探，試探失敗會重新計時 |
| 重試次數比 `max_attempts` 少 | 查 metrics `events` 的 `retry_stopped_circuit_open` 或 `retry_stopped_rate_limit`：開路或配額用完時不再重試 |
| `TimeoutError` 直接拋到呼叫端 | 重試用完或被擋下時會拋出最後一次的傳輸例外；`transport_errors` 與 `transport_error_TimeoutError` 事件記錄次數 |
| rate limit blocking | 調整上游 polling interval 或改用 bounded queue |
| response validation 失敗 | 確認回應 JSON 包含 `status` 與 `payload` |

## Best Practices

- timeout 是每個外部依賴的必備契約，不應使用無限等待。
- retry 只適合暫時性錯誤，且必須遵守 idempotency 規則。
- circuit breaker 是保護本服務與外部設備的 fail-safe，不是隱藏故障。
- 對 PLC/DDC/SCADA gateway，polling interval、timeout、retry 與 alarm policy 要一起設計。
