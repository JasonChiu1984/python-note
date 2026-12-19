"""Validate the tutorial's pre-3.15 TaskGroup stop example on Python 3.11+."""
import asyncio
from pathlib import Path
import re
import unittest


class TestTaskGroupStop(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, fail):
        page = Path(__file__).resolve().parents[1] / "python_3_15_worker.html"
        card = page.read_text(encoding="utf-8").split("id: 'tg-cancel',", 1)[1]
        code = re.search(r"oldCode: `(.*?)`,", card, re.DOTALL).group(1)
        entered, stopped = set(), set()
        ready, stop = asyncio.Event(), asyncio.Event()

        async def worker(index, _queue):
            entered.add(index)
            if len(entered) == 4:
                ready.set()
            try:
                await asyncio.Future()
            finally:
                stopped.add(index)
                if fail and index == 0:
                    raise ValueError("worker failure during cleanup")

        async def signal():
            await asyncio.wait_for(ready.wait(), 2)
            stop.set()

        namespace = {"worker_loop": worker}
        exec(compile(code, str(page), "exec"), namespace)
        async with asyncio.TaskGroup() as group:
            group.create_task(signal())
            run = namespace["run_worker_pool"](asyncio.Queue(), stop)
            if fail:
                with self.assertRaises(ExceptionGroup) as captured:
                    await asyncio.wait_for(run, 2)
                self.assertEqual([type(x) for x in captured.exception.exceptions], [ValueError])
            else:
                await asyncio.wait_for(run, 2)
        self.assertEqual(stopped, {0, 1, 2, 3})

    async def test_normal_stop(self):
        await self.exercise(False)

    async def test_unrelated_worker_failure_propagates(self):
        await self.exercise(True)
