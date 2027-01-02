"""Around a turn: the KB check after it (overlapping turns share runs, a failure still reports), and
a message queued while the turn before it is still starting.

    .venv/bin/python -m unittest core.harness.post_write_gate_tests
"""
import asyncio
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException
from fastapi.testclient import TestClient

from core.harness import ops_api, server
from core.harness.concurrency import ConcurrencyManager
from core.harness.server import SessionHub


class PostWriteGateTests(unittest.IsolatedAsyncioTestCase):
    async def test_turns_ending_during_a_run_share_the_next_one(self):
        conc = ConcurrencyManager(Path("."))
        started, release, runs = threading.Event(), threading.Event(), []

        def gate():
            runs.append(len(runs) + 1)
            n = runs[-1]
            started.set()
            release.wait(5)
            return {"run": n}

        conc._gate = gate
        first = asyncio.create_task(conc.run_kb_post_write_gate())
        await asyncio.to_thread(started.wait, 5)
        later = [asyncio.create_task(conc.run_kb_post_write_gate()) for _ in range(4)]
        await asyncio.sleep(0.05)
        self.assertEqual(runs, [1])  # never two at once
        release.set()
        self.assertEqual(await first, {"run": 1})
        self.assertEqual(await asyncio.gather(*later), [{"run": 2}] * 4)

    async def test_a_check_that_cannot_run_is_reported_on_the_reply(self):
        saved, sent = [], []

        async def broken():
            raise OSError("no such file")

        async def broadcast(sid, event):
            sent.append(event)

        hub = types.SimpleNamespace(
            conc=types.SimpleNamespace(run_kb_post_write_gate=broken), broadcast=broadcast,
            store=types.SimpleNamespace(update_message_meta=lambda *a: saved.append(a)))
        await SessionHub._gate_reply(hub, "s1", 7)
        self.assertEqual(saved[0][:2], ("s1", 7))
        self.assertFalse(saved[0][2]["gate"]["ok"])
        self.assertEqual((sent[0]["type"], sent[0]["message_id"]), ("gate_result", 7))


class CommandViewTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_slow_ps_does_not_hold_up_the_chats(self):
        def slow_ps():
            time.sleep(0.6)
            return {}

        with tempfile.TemporaryDirectory() as td, mock.patch.dict("os.environ"), \
             mock.patch.object(server, "require_auth"), mock.patch.object(ops_api, "process_table", slow_ps):
            app = server.create_app(Path(td))
            view = next(r.endpoint for r in app.routes if getattr(r, "path", "") == "/api/ops")
            asked, beats = asyncio.create_task(view(None)), 0
            while not asked.done():
                await asyncio.sleep(0.02)
                beats += 1
            self.assertEqual((await asked)["turns"], [])
            self.assertGreater(beats, 10)


class QueueWhileStartingTests(unittest.TestCase):
    def send(self, queue):
        """POST a prompt that finds no turn running, then loses the race to one that was starting."""
        with tempfile.TemporaryDirectory() as td, mock.patch.dict("os.environ"):  # create_app sets one
            app = server.create_app(Path(td))
            lost = HTTPException(status_code=409, detail="This session already has a turn running.")
            with mock.patch.object(server, "require_auth"), \
                 mock.patch.object(SessionHub, "is_running", side_effect=[False, True]), \
                 mock.patch.object(SessionHub, "start_turn", side_effect=lost), \
                 mock.patch.object(SessionHub, "enqueue_prompt", return_value={"id": "q1"}) as enqueue:
                r = TestClient(app).post("/api/sessions/s1/prompt", json={"prompt": "next", "queue": True} if queue else {"prompt": "next"})
                return r, enqueue

    def test_a_queued_message_waits_behind_it(self):
        r, enqueue = self.send(queue=True)
        self.assertEqual((r.status_code, r.json()["queued"]), (200, True))
        enqueue.assert_called_once()

    def test_a_plain_message_is_still_refused(self):
        r, enqueue = self.send(queue=False)
        self.assertEqual(r.status_code, 409)
        enqueue.assert_not_called()


if __name__ == "__main__":
    unittest.main()
