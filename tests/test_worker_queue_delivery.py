"""The queue shutdown tutorial must not promise successful delivery."""
import asyncio
from pathlib import Path
import re

import pytest


def test_drain_snippet_accounts_for_failed_job_without_claiming_delivery():
    page = Path(__file__).resolve().parents[1] / "python_3_15_worker.html"
    text = page.read_text(encoding="utf-8")
    card = text.split("id: 'bounded-queue',", 1)[1].split("id: 'frozendict-sentinel',", 1)[0]
    assert "排空不等於交付" in card
    assert "不代表處理成功或資料已持久化" in card
    assert "零任務遺失" not in card
    if not hasattr(asyncio.Queue, "shutdown"):
        return
    code = re.search(r"newCode: `(.*?)`,", card, re.DOTALL).group(1)

    async def handle_job(job):
        raise ValueError("failed before delivery")

    async def exercise():
        ns = {"asyncio": asyncio, "Job": str, "handle_job": handle_job}
        exec(compile(code, str(page), "exec"), ns)
        q = ns["queue"]
        await q.put("queued job")
        await ns["graceful_drain"]()
        with pytest.raises(ValueError, match="failed before delivery"):
            await ns["worker"](0)
        await asyncio.wait_for(q.join(), timeout=1)
        with pytest.raises(asyncio.QueueShutDown):
            await q.get()

    asyncio.run(exercise())


def test_frozendict_card_distinguishes_immutable_mapping_from_hashable_values():
    import builtins

    page = Path(__file__).resolve().parents[1] / "python_3_15_worker.html"
    text = page.read_text(encoding="utf-8")
    card = text.split("id: 'frozendict-sentinel',", 1)[1].split("id: 'timeout-retry-idempotent',", 1)[0]
    assert "內容可雜湊才當快取鍵" in card
    assert "共享的可變物件仍可被修改" in card
    if not hasattr(builtins, "frozendict"):
        return
    code = re.search(r"newCode: `(.*?)`,", card, re.DOTALL).group(1)
    ns = {}
    exec(compile(code, str(page), "exec"), ns)
    assert isinstance(hash(ns["DEFAULT_HEADERS"]), int)
    values = []
    mapped = builtins.frozendict(headers=values)
    values.append("authorization")
    assert mapped["headers"] == ["authorization"]
    with pytest.raises(TypeError):
        hash(mapped)
