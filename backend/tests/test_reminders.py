import asyncio
import json
import tempfile
import time
from pathlib import Path

from app.automation.reminders import ReminderService


def test_reminder_fires_and_is_removed():
    path = Path(tempfile.mkdtemp()) / "r.json"
    fired = []

    async def scenario():
        async def notify(p):
            fired.append(p)
        svc = ReminderService(path, notify)
        svc.add("beber água", seconds=0.2)
        svc.add("", seconds=0.3, kind="timer")
        assert len(svc.list()) == 2
        await asyncio.sleep(0.6)
        return svc.list()

    pending = asyncio.run(scenario())
    assert pending == []
    assert [f["message"] for f in fired] == ["Lembrete: beber água.", "O seu timer terminou."]
    assert json.loads(path.read_text()) == []


def test_reminders_survive_restart_and_late_ones_apologize():
    path = Path(tempfile.mkdtemp()) / "r.json"
    path.write_text(json.dumps([{"id": "a", "text": "reunião", "due": time.time() - 3600, "kind": "lembrete", "created": 0}]))
    fired = []

    async def scenario():
        async def notify(p):
            fired.append(p)
        svc = ReminderService(path, notify)
        svc.start()
        await asyncio.sleep(0.1)

    asyncio.run(scenario())
    assert fired and "atraso" in fired[0]["message"]


def test_cancel_next_and_all():
    path = Path(tempfile.mkdtemp()) / "r.json"

    async def scenario():
        svc = ReminderService(path)
        svc.add("a", seconds=100)
        svc.add("b", seconds=50)
        svc.add("c", seconds=200)
        assert svc.cancel() == 1                     # cancela o próximo (b)
        assert [r["text"] for r in svc.list()] == ["a", "c"]
        assert svc.cancel_all() == 2
        return svc.list()

    assert asyncio.run(scenario()) == []
