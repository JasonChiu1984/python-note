from __future__ import annotations

import unittest
from dataclasses import replace

from batch_scheduler_engineering.runner import BatchJobRunner, JobConfig, LeaseConflictError, SchedulerExecutionError


class BatchSchedulerEngineeringTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = BatchJobRunner()
        self.job = JobConfig(
            name="nightly-reconciliation",
            owner="team-ops",
            schedule="0 2 * * *",
            checkpoint_key="reconcile:last-item",
            max_attempts=3,
        )

    def test_checkpoint_resume_skips_completed_items(self) -> None:
        seen: list[int] = []
        self.runner.run_job(self.job, [0, 1, 2], "worker-a", lambda item: seen.append(item))
        self.runner.run_job(self.job, [0, 1, 2, 3, 4], "worker-a", lambda item: seen.append(item))
        self.assertEqual(seen, [0, 1, 2, 3, 4])

    def test_lease_conflict_is_rejected(self) -> None:
        self.runner.acquire_lease(self.job, "worker-a")
        with self.assertRaises(LeaseConflictError):
            self.runner.acquire_lease(self.job, "worker-b")

    def test_same_worker_reentry_keeps_outer_lease_and_checkpoint(self) -> None:
        nested_items: list[int] = []

        def handler(item: int) -> None:
            self.assertEqual(item, 1)
            with self.assertRaises(LeaseConflictError):
                self.runner.run_job(self.job, [2], "worker-a", nested_items.append)
            self.assertEqual(self.runner.get_checkpoint(self.job), -1)
            with self.assertRaises(LeaseConflictError):
                self.runner.acquire_lease(self.job, "worker-b")

        self.runner.run_job(self.job, [1], "worker-a", handler)
        self.assertEqual(nested_items, [])
        self.assertEqual(self.runner.get_checkpoint(self.job), 1)
        self.runner.run_job(self.job, [2], "worker-a", nested_items.append)
        self.assertEqual(nested_items, [2])
        self.assertEqual(self.runner.get_checkpoint(self.job), 2)

    def test_resume_cursor_is_isolated_by_job_name_and_key(self) -> None:
        runner = BatchJobRunner()
        ahu = JobConfig("ahu", "ops", "daily", "daily")
        vav = JobConfig("vav", "ops", "daily", "daily")
        secondary = JobConfig("ahu", "ops", "daily", "secondary")
        seen = []
        first = runner.run_job(ahu, [1, 2, 3], "a", seen.append)
        self.assertEqual((first["processed"], first["last_checkpoint"]), (3, 3))
        seen.clear()
        other = runner.run_job(vav, [1, 2], "b", seen.append)
        self.assertEqual((other["processed"], other["last_checkpoint"]), (2, 2))
        self.assertEqual(seen, [1, 2])
        self.assertEqual(runner.get_checkpoint(secondary), -1)
        runner.run_job(secondary, [1], "a", seen.append)
        seen.clear()
        replay = runner.run_job(vav, [1, 2, 3], "b", seen.append, backfill_from=1)
        self.assertEqual((replay["last_checkpoint"], replay["last_replayed_item"]), (2, 3))
        self.assertEqual(seen, [1, 2, 3])
        seen.clear()
        runner.run_job(ahu, [1, 2, 3, 4], "a", seen.append)
        self.assertEqual(seen, [4])
        self.assertEqual([runner.get_checkpoint(j) for j in (ahu, vav, secondary)], [4, 2, 1])

    def test_dead_letter_report_covers_only_this_run_and_has_no_history_alias(self) -> None:
        runner = BatchJobRunner()
        ahu = JobConfig("ahu", "ops", "daily", "daily", max_attempts=1)
        vav = JobConfig("vav", "ops", "daily", "daily", max_attempts=1)

        def fail(item: int) -> None:
            raise SchedulerExecutionError(f"failed {item}")

        first = runner.run_job(ahu, [5], "a", fail)
        second = runner.run_job(vav, [5], "b", fail)
        repeated = runner.run_job(vav, [5], "b", fail)
        succeeded = runner.run_job(vav, [6], "b", lambda item: None)
        empty = runner.run_job(vav, [], "b", fail)
        backfill = runner.run_job(vav, [5], "b", fail, backfill_from=5)
        reports = [first, second, repeated, succeeded, empty, backfill]
        for report, names in zip(reports, [["ahu"], ["vav"], ["vav"], [], [], ["vav"]]):
            self.assertEqual(report["dead_letter_count"], len(names))
            self.assertEqual([row["job_name"] for row in report["dead_letters"]], names)
        self.assertEqual(backfill["last_checkpoint"], 6)
        second["dead_letters"][0]["item"] = 999
        history = runner.dead_letters()
        self.assertEqual([row["item"] for row in history], [5, 5, 5, 5])
        history[0]["reason"] = "edited"
        self.assertEqual(runner.dead_letters()[0]["reason"], "failed 5")
        self.assertEqual(first["dead_letters"][0]["reason"], "failed 5")

    def test_failure_evidence_distinguishes_streams_with_the_same_job_name(self) -> None:
        north = replace(self.job, checkpoint_key="north", max_attempts=1)
        south = replace(north, checkpoint_key="south")

        def handle(item: int) -> None:
            if item == 5:
                raise SchedulerExecutionError("missing input")

        reports = [self.runner.run_job(job, [5, 6], "normal", handle)
                   for job in (north, south)]
        history = self.runner.dead_letters()
        for report, row, key in zip(reports, history, ("north", "south"), strict=True):
            self.assertEqual(report["checkpoint_key"], key)
            self.assertEqual((report["last_checkpoint"], report["dead_letter_count"]), (6, 1))
            self.assertEqual(report["dead_letters"], [row])
            self.assertEqual(row, {"job_name": self.job.name, "checkpoint_key": key,
                                   "item": 5, "attempts": 1, "reason": "missing input"})

        reports[0]["dead_letters"][0]["checkpoint_key"] = "edited"
        history[1]["checkpoint_key"] = "edited-copy"
        self.assertEqual([row["checkpoint_key"] for row in self.runner.dead_letters()], ["north", "south"])

        replayed: list[int] = []
        replay = self.runner.run_job(north, [5], "review", replayed.append, backfill_from=5)
        self.assertEqual((replayed, replay["checkpoint_key"], replay["dead_letter_count"]), ([5], "north", 0))
        self.assertEqual(replay["dead_letters"], [])
        self.assertEqual([self.runner.get_checkpoint(job) for job in (north, south)], [6, 6])
        self.assertEqual(len(self.runner.dead_letters()), 2)

    def test_retry_then_success_updates_checkpoint(self) -> None:
        attempts = {2: 1}

        def flaky(item: int) -> None:
            remaining = attempts.get(item, 0)
            if remaining:
                attempts[item] = remaining - 1
                raise SchedulerExecutionError("retryable")

        report = self.runner.run_job(self.job, [0, 1, 2], "worker-a", flaky)
        self.assertEqual(report["processed"], 3)
        self.assertEqual(report["retries"], 1)
        self.assertEqual(report["last_checkpoint"], 2)

    def test_dead_letter_after_retry_budget(self) -> None:
        def broken(_: int) -> None:
            raise SchedulerExecutionError("broken item")

        report = self.runner.run_job(self.job, [5], "worker-a", broken)
        self.assertEqual(report["dead_letter_count"], 1)
        self.assertEqual(report["dead_letters"][0]["item"], 5)

    def test_backfill_mode_reprocesses_window(self) -> None:
        seen: list[int] = []
        self.runner.run_job(self.job, [0, 1, 2], "worker-a", lambda item: seen.append(item))
        report = self.runner.run_job(self.job, [1, 2], "worker-b", lambda item: seen.append(item), backfill_from=1)
        self.assertTrue(report["backfill_mode"])
        self.assertEqual(seen, [0, 1, 2, 1, 2])

    def test_historical_backfill_does_not_move_normal_checkpoint(self) -> None:
        self.runner.run_job(self.job, [0, 1, 2, 3, 4], "normal", lambda _: None)
        replayed: list[int] = []
        report = self.runner.run_job(self.job, [1, 2], "review", replayed.append, backfill_from=1)
        self.assertEqual(replayed, [1, 2])
        self.assertEqual(report["last_replayed_item"], 2)
        self.assertEqual(report["last_checkpoint"], 4)
        self.assertEqual(self.runner.get_checkpoint(self.job), 4)
        seen: list[int] = []
        report = self.runner.run_job(self.job, [0, 1, 2, 3, 4, 5], "normal", seen.append)
        self.assertEqual(seen, [5])
        self.assertEqual(report["last_checkpoint"], 5)
        self.assertIsNone(report["last_replayed_item"])

    def test_invalid_backfill_bound_rejected_before_lease_or_work(self) -> None:
        from unittest.mock import patch

        self.runner.run_job(self.job, [2], "normal", lambda _: None)
        seen: list[int] = []
        with patch.object(self.runner, "acquire_lease", wraps=self.runner.acquire_lease) as lease:
            for bound in (float("nan"), float("inf"), -float("inf"), -1, True, False, 1.5, 2.0, "2"):
                with self.subTest(bound=bound):
                    with self.assertRaisesRegex(ValueError, "backfill_from must be a non-negative integer"):
                        self.runner.run_job(self.job, [1, 2, 3], "review", seen.append, backfill_from=bound)
                    self.assertEqual(seen, [])
                    self.assertEqual(self.runner.get_checkpoint(self.job), 2)
                    self.assertEqual(self.runner.dead_letters(), [])
            lease.assert_not_called()

    def test_backfill_zero_and_inclusive_sparse_bound(self) -> None:
        self.runner.run_job(self.job, [1, 4], "normal", lambda _: None)
        for bound, expected in ((0, [1, 4, 9]), (4, [4, 9]), (5, [9]), (10, [])):
            with self.subTest(bound=bound):
                seen: list[int] = []
                report = self.runner.run_job(self.job, [1, 4, 9], "review", seen.append, backfill_from=bound)
                self.assertEqual(seen, expected)
                self.assertTrue(report["backfill_mode"])
                self.assertEqual(report["last_checkpoint"], 4)
                self.assertEqual(report["last_replayed_item"], expected[-1] if expected else None)
                self.assertEqual(self.runner.get_checkpoint(self.job), 4)

    def test_backfill_beyond_checkpoint_does_not_skip_normal_work(self) -> None:
        self.runner.run_job(self.job, [0, 1, 2, 3, 4], "normal", lambda _: None)
        replayed: list[int] = []
        report = self.runner.run_job(self.job, [6], "review", replayed.append, backfill_from=6)
        self.assertEqual(replayed, [6])
        self.assertEqual(report["last_replayed_item"], 6)
        self.assertEqual(report["last_checkpoint"], 4)
        self.assertEqual(self.runner.get_checkpoint(self.job), 4)
        seen: list[int] = []
        self.runner.run_job(self.job, [0, 1, 2, 3, 4, 5, 6], "normal", seen.append)
        self.assertEqual(seen, [5, 6])

    def test_invalid_batch_is_rejected_before_side_effects(self) -> None:
        self.runner.run_job(self.job, [0], "normal", lambda _: None)
        for items, error in (
            ([1, 3, 2], "strictly increasing"),
            ([1, 2, 2], "strictly increasing"),
            ([-1, 1], "non-negative integers"),
            ([1, True], "non-negative integers"),
            ([1, 2.0], "non-negative integers"),
        ):
            for backfill in (None, 0):
                with self.subTest(items=items, backfill=backfill):
                    seen: list[int] = []
                    with self.assertRaisesRegex(ValueError, error):
                        self.runner.run_job(self.job, items, "review", seen.append, backfill_from=backfill)
                    self.assertEqual(seen, [])
                    self.assertEqual(self.runner.get_checkpoint(self.job), 0)
                    self.assertEqual(self.runner.dead_letters(), [])

    def test_invalid_attempt_budget_rejects_normal_and_backfill_without_work(self) -> None:
        self.runner.run_job(self.job, [0], "normal", lambda _: None)
        for budget in (0, -1, True, 1.5, "2", float("inf"), float("nan")):
            for backfill in (None, 1):
                with self.subTest(budget=budget, backfill=backfill):
                    seen: list[int] = []
                    job = replace(self.job, max_attempts=budget)
                    with self.assertRaisesRegex(ValueError, "max_attempts must be a positive integer"):
                        self.runner.run_job(job, [1], "review", seen.append, backfill_from=backfill)
                    self.assertEqual(seen, [])
                    self.assertEqual(self.runner.get_checkpoint(self.job), 0)
                    self.assertEqual(self.runner.dead_letters(), [])

    def test_one_attempt_means_one_call_and_no_retry(self) -> None:
        seen: list[int] = []

        def fails_once_or_more(item: int) -> None:
            seen.append(item)
            raise SchedulerExecutionError("transient")

        report = self.runner.run_job(
            replace(self.job, max_attempts=1), [0], "normal", fails_once_or_more
        )
        self.assertEqual(seen, [0])
        self.assertEqual(report["retries"], 0)
        self.assertEqual(report["processed"], 0)
        self.assertEqual(report["dead_letters"][0]["attempts"], 1)

    def test_sparse_batch_and_input_snapshot(self) -> None:
        items = [0, 2, 5]
        seen: list[int] = []

        def handler(item: int) -> None:
            seen.append(item)
            if item == 0:
                items.append(7)

        report = self.runner.run_job(self.job, items, "normal", handler)
        self.assertEqual(seen, [0, 2, 5])
        self.assertEqual(report["last_checkpoint"], 5)
