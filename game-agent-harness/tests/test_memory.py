import asyncio
import json
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import AsyncMock

from game_agent_harness.core.loop import Loop
from game_agent_harness.core.memory import Sash, Turn
from game_agent_harness.providers import GeminiLive, Realtime


class MemoryTests(unittest.TestCase):
    def test_session_json_cache(self):
        with tempfile.TemporaryDirectory() as folder, chdir(folder):
            memory = Sash(3, 1)
            directory = memory.start_cache()
            self.assertEqual(directory.parent, Path.cwd() / ".runtime" / "sessions")
            self.assertNotEqual(directory, Sash().start_cache())
            memory.commit(Turn("go", b"old"))
            turn = Turn("go", b"frame", "Door open")
            turn.record({"name": "actions", "arguments": "{}"}, "simulated")
            memory.commit(turn)
            files = list(directory.iterdir())
            self.assertEqual(len(files), 1)
            data = json.loads(files[0].read_text())
            self.assertEqual(data["window"], "episode")
            self.assertEqual(data["image_jpeg_base64"], "ZnJhbWU=")
            self.assertEqual(data["tools"][0]["output"], "simulated")
            memory.commit(Turn("wait", None))
            self.assertTrue(files[0].exists())
            memory.commit(Turn("go", None, "Entered"))
            self.assertEqual([p.name for p in directory.iterdir()], ["00000004.json"])

    def test_rolling_cache(self):
        with tempfile.TemporaryDirectory() as folder, chdir(folder):
            memory = Sash(2, instant=True)
            directory = memory.start_cache()
            for i in range(4):
                memory.commit(Turn(str(i), None))
            self.assertEqual(
                sorted(json.loads(p.read_text())["turn"] for p in directory.iterdir()),
                [3, 4],
            )

    def test_promotion_and_sliding_retention(self):
        memory = Sash()
        for n in range(16):
            memory.commit(Turn("walk", b"old", "  "))
            turn = Turn("go", bytes([n]), f"Room {n}")
            turn.record({"name": "actions", "arguments": "{}"}, "simulated")
            memory.commit(turn)
            self.assertFalse(memory.recent)
        memory.commit(Turn("wait", b"now"))
        self.assertEqual(len(memory.episodes), 15)
        self.assertEqual(
            [t.image for t in memory.history()],
            [bytes([i]) for i in range(1, 16)] + [b"now"],
        )
        self.assertEqual(
            json.loads(memory.episodes[-1].evidence())["events"][0]["result"],
            "simulated",
        )

    def test_silent_checkpoint(self):
        memory = Sash()
        for _ in range(119):
            memory.commit(Turn("walk", b"old"))
        self.assertIn("factual update", memory.prompt("go"))
        memory.commit(Turn("walk", b"boundary"))
        self.assertEqual(len(memory.recent), 0)
        self.assertEqual(memory.refresh()[0].image, b"boundary")
        self.assertEqual(memory.refresh(), ())
        self.assertEqual(memory.prompt("go"), "go")

    def test_instant(self):
        memory = Sash(2, 1, instant=True)
        for i in range(4):
            memory.commit(Turn(str(i), None, "ignore"))
        self.assertFalse(memory.episodes)
        self.assertEqual([t.text for t in memory.history()], ["2", "3"])
        self.assertFalse(memory.recent[0].commentary)
        self.assertFalse(Sash().recent)

    def test_invalid_capacity(self):
        for sizes in ((0, 1), (1, -1)):
            with self.assertRaises(ValueError):
                Sash(*sizes)


class LiveMemoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_realtime_recall_precedes_current_frame(self):
        api = Realtime("ws://localhost", "test", {})
        api.send = AsyncMock()
        api.memory = Sash(1)
        api.memory.commit(Turn("go", b"old", "Found door"))
        await api.observe("continue", b"now", None)
        items = api.send.await_args.kwargs["item"]["content"]
        self.assertIn("Found door", items[0]["text"])
        self.assertTrue(items[1]["image_url"].endswith("b2xk"))
        self.assertTrue(items[-1]["image_url"].endswith("bm93"))

    async def test_gemini_recall(self):
        api = GeminiLive("test", "local-test")
        api.memory = Sash(1)
        api.memory.commit(Turn("go", b"old", "Found door"))
        api.session = AsyncMock()
        await api.video(1, b"now")
        loop = Loop(api, None, 3)
        loop.text("continue")
        api.session.send_client_content.side_effect = asyncio.CancelledError
        with self.assertRaises(asyncio.CancelledError):
            await api.prompts(loop, 0, True)
        parts = api.session.send_client_content.await_args.kwargs["turns"].parts
        self.assertIn("Found door", parts[0].text)
        self.assertEqual(
            [part.inline_data.data for part in parts if part.inline_data],
            [b"old", b"now"],
        )
        self.assertIn("continue", parts[-1].text)
