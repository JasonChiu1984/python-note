from __future__ import annotations

import json

from batch_scheduler_engineering.runner import BatchJobRunner, JobConfig, SchedulerExecutionError


def main() -> None:
    runner = BatchJobRunner()
    job = JobConfig(
        name="nightly-reconciliation",
        owner="team-ops",
        schedule="0 2 * * *",
        checkpoint_key="reconcile:last-item",
        max_attempts=3,
    )
    failures: dict[int, int] = {2: 1, 5: 3}
    attempts: list[int] = []
    replayed: list[int] = []

    def handler(item: int) -> None:
        attempts.append(item)
        remaining = failures.get(item, 0)
        if remaining:
            failures[item] = remaining - 1
            raise SchedulerExecutionError(f"simulated failure on item {item}")

    first = runner.run_job(job, [0, 1, 2, 3], "worker-a", handler)
    if (attempts != [0, 1, 2, 2, 3] or first["processed"] != 4
            or first["retries"] != 1 or first["last_checkpoint"] != 3
            or first["dead_letter_count"] != 0 or first["dead_letters"]):
        raise SystemExit("batch scheduler smoke failed: first run")
    attempts.clear()

    second = runner.run_job(job, [0, 1, 2, 3, 4, 5], "worker-a", handler)
    dead_letters = second["dead_letters"]
    if (attempts != [4, 5, 5, 5] or second["processed"] != 1
            or second["retries"] != 2 or second["last_checkpoint"] != 4
            or second["dead_letter_count"] != 1 or len(dead_letters) != 1
            or dead_letters[0]["item"] != 5 or dead_letters[0]["attempts"] != 3):
        raise SystemExit("batch scheduler smoke failed: routine resume")

    backfill = runner.run_job(job, [1, 2, 3], "worker-b", replayed.append, backfill_from=1)
    if (replayed != [1, 2, 3] or backfill["backfill_mode"] is not True
            or backfill["processed"] != 3 or backfill["last_replayed_item"] != 3
            or backfill["last_checkpoint"] != 4 or runner.get_checkpoint(job) != 4
            or backfill["dead_letter_count"] != 0 or backfill["dead_letters"]):
        raise SystemExit("batch scheduler smoke failed: backfill")

    print(json.dumps({"first": first, "second": second, "backfill": backfill}, ensure_ascii=False, indent=2))
    print("batch scheduler smoke passed: checkpoint + retry + dead-letter + backfill")


if __name__ == "__main__":
    main()
