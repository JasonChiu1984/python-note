"""The lesson's outer wait_for includes semaphore admission, not only I/O."""
import asyncio
from pathlib import Path
import runpy
import unittest


class ExtensionQueueTimeoutTests(unittest.IsolatedAsyncioTestCase):
    async def test_queued_meter_timeout_and_cleanup(self):
        module = runpy.run_path(str(Path(__file__).resolve().parents[1] /
            "extensions/python_async_concurrency_engineering_tutorial/example.py"))
        read = module["read_meter"]
        read.__globals__["DELAYS"] = {"M01": 3600, "M02": 0}
        sem = asyncio.Semaphore(1)
        active, peak = [0], [0]
        slow = asyncio.create_task(read("M01", sem, active, peak))
        try:
            await asyncio.sleep(0)
            self.assertEqual(active, [1])
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(read("M02", sem, active, peak), 0.01)
            self.assertEqual(active, [1])  # M02 never acquired a permit.
            self.assertTrue(sem.locked())
        finally:
            slow.cancel()
            await asyncio.gather(slow, return_exceptions=True)
        self.assertEqual((active, peak), ([0], [1]))
        self.assertFalse(sem.locked())
        self.assertEqual(await asyncio.wait_for(read("M02", sem, active, peak), 1),
                         ("M02", 102))


if __name__ == "__main__":
    unittest.main()
