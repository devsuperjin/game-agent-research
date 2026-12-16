import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from game_agent_harness.core.prompt import load_prompt
from game_agent_harness.providers import (
    Chat,
    GeminiLive,
    Realtime,
    create_provider,
    session,
)
from game_agent_harness.tools import Tools


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    @patch.dict(os.environ, {"GEMINI_API_KEY": "dummy"}, clear=True)
    async def test_selection_and_key_isolation(self):
        default = create_provider()
        self.assertIsInstance(default, GeminiLive)
        self.assertEqual(default.model, "gemini-4-live")
        self.assertEqual(create_provider("gemini-live", model="custom").model, "custom")
        for name, scheme, cls in (("chat", "http", Chat), ("realtime", "ws", Realtime)):
            for explicit in (None, name):
                api = create_provider(explicit, f"{scheme}://localhost:8000/v1", "mock")
                self.assertIsInstance(api, cls)
                headers = api.client.headers if cls is Chat else api.headers
                self.assertNotIn("Authorization", headers)
                await api.close()
        api = create_provider("chat", "http://localhost:8000/v1", "mock", timeout=90)
        self.assertEqual(api.client.timeout.read, 90)
        await api.close()

    def test_invalid_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            for args in [
                (),
                ("chat", "ws://localhost", "x"),
                ("realtime", "https://localhost", "x"),
                ("gemini-live", "https://localhost", "x"),
                (None, "http://localhost", None),
            ]:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    create_provider(*args)

    async def test_close_on_start_failure(self):
        api = AsyncMock()
        api.start.side_effect = RuntimeError("offline")
        with self.assertRaisesRegex(RuntimeError, "offline"):
            async with session(api, load_prompt(), Tools()):
                self.fail("Session unexpectedly started")
        api.close.assert_awaited_once()

    def test_prompt(self):
        self.assertIn("actions", load_prompt())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "custom.txt"
            path.write_text("Custom goal", encoding="utf-8")
            self.assertEqual(load_prompt(path), "Custom goal")
