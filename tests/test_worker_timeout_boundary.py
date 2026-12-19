"""Test the cooperative timeout/retry contract of the tutorial blueprint."""
import asyncio
from pathlib import Path
from random import Random
from textwrap import dedent
from types import SimpleNamespace
import unittest


class TestWorkerTimeoutBoundary(unittest.IsolatedAsyncioTestCase):
    async def test_retry_starts_only_after_demo_attempt_is_cancelled(self):
        page_path = Path(__file__).resolve().parents[1] / "python_3_15_worker.html"
        page = page_path.read_text(encoding="utf-8")
        self.assertIn("等待逾時，不代表 PDF 已停止", page)
        retry = page.split("    async def _execute_serialized", 1)[1].split(
            "    async def _worker_loop", 1
        )[0]
        sample = page.split("    async def sample_handler", 1)[1].split(
            "    system = ControllableWorkerSystem", 1
        )[0]
        self.assertNotIn("to_thread", sample)
        self.assertNotIn("heavy_pdf_sdk", sample)

        states = []
        started, ended = 0, 0

        class TransientDownstreamError(Exception):
            pass

        class Job:
            idempotency_key = "demo"

            def effective_timeout(self, _cfg):
                return 0.02

        async def substitute_sleep(_delay):
            nonlocal started, ended
            self.assertEqual(started, ended)
            started += 1
            attempt = started
            states.append(("start", attempt))
            try:
                if attempt == 1:
                    await asyncio.Future()
            finally:
                ended += 1
                states.append(("end", attempt))

        async def already_done(_key):
            return False

        async def mark_done(key):
            states.append(("done", key))

        async def dlq(_job, reason):
            self.fail(f"unexpected dead letter: {reason}")

        namespace = {"Job": Job, "random": Random(0), "asyncio": asyncio,
                     "TransientDownstreamError": TransientDownstreamError}
        exec(compile(dedent("    async def _execute_serialized" + retry), str(page_path), "exec"), namespace)
        sample_ns = {"Job": Job, "asyncio": SimpleNamespace(sleep=substitute_sleep)}
        exec(compile(dedent("    async def sample_handler" + sample), str(page_path), "exec"), sample_ns)
        system = SimpleNamespace(sem=asyncio.Semaphore(1),
                                 cfg=SimpleNamespace(max_attempts=2, base_backoff_sec=0),
                                 idem=SimpleNamespace(already_done=already_done, mark_done=mark_done),
                                 dlq_publish=dlq, handler=sample_ns["sample_handler"], sleep_fn=asyncio.sleep)
        await asyncio.wait_for(namespace["_execute_serialized"](system, Job()), 2)
        self.assertEqual(states, [("start", 1), ("end", 1), ("start", 2), ("end", 2), ("done", "demo")])
