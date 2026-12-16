import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from game_agent_harness import tools
from game_agent_harness.core.loop import Loop


class DiscoveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(
            patch.object(tools, "__path__", [*tools.__path__, str(self.folder)])
        )
        readme = (Path(__file__).parents[2] / "README.md").read_text()
        self.example = (
            readme.split("### Add a tool")[1].split("```python\n")[1].split("```")[0]
        )
        self.module("fixture_echo", self.example)

    def module(self, name, source):
        (self.folder / f"{name}.py").write_text(source)
        self.addCleanup(sys.modules.pop, f"{tools.__name__}.{name}", None)

    async def test_automatic_discovery(self):
        self.module("_ignored", "raise RuntimeError('private module was imported')")
        self.module(
            "fixture_helpers",
            "from .fixture_echo import echo\nasync def helper(): pass",
        )
        registry = tools.Tools()
        self.assertNotIn("helper", registry.registry)
        decl = next(d for d in registry.declarations() if d["name"] == "echo")
        self.assertEqual(decl["parameters"]["required"], ["message"])
        self.assertIn("connectivity", decl["description"])
        call = {"name": "echo", "arguments": '{"message":"hello"}', "id": "1"}
        result = await registry.dispatch(call, lambda: True)
        self.assertEqual(json.loads(result), {"message": "hello"})
        invalid = dict(call, id="2", arguments='{"message":123}')
        self.assertIn(
            "error", json.loads(await registry.dispatch(invalid, lambda: True))
        )

    def test_duplicate_names(self):
        self.module("fixture_duplicate", self.example)
        with self.assertRaisesRegex(ValueError, "Duplicate tool name: echo"):
            tools.Tools()

    async def test_session_binding_and_action_budget(self):
        self.module(
            "fixture_move",
            '''from . import Arguments, tool
@tool(Arguments, action=True)
async def idle(data, *, execute):
    """Test session binding."""
    if execute:
        execute("idle")
    return {"simulated": execute is None}
''',
        )
        out = []
        registry = tools.Tools(out.append)
        dry = tools.Tools()
        call = {"name": "idle", "arguments": "{}", "id": "1"}
        self.assertTrue(json.loads(await dry.dispatch(call, lambda: True))["simulated"])
        api = AsyncMock()
        api.generate.return_value = [
            call,
            {"name": "actions", "arguments": '{"kind":"tap","key":"w"}', "id": "2"},
            {"name": "echo", "arguments": '{"message":"ok"}', "id": "3"},
        ]
        await Loop(api, registry, 3).decide()
        self.assertEqual(out, ["idle"])
        self.assertIn("Only one action", api.result.await_args_list[1].args[1])
        self.assertEqual(json.loads(api.result.await_args.args[1]), {"message": "ok"})

    async def test_async_execution(self):
        seen = []

        async def execute(data):
            await asyncio.sleep(0)
            seen.append(data.kind)

        registry = tools.Tools(execute)
        action = {"name": "actions", "arguments": '{"kind":"tap","key":"w"}', "id": "1"}
        result = await registry.dispatch(action, lambda: True)
        self.assertEqual(json.loads(result), {"status": "executed"})
        self.assertEqual(seen, ["tap"])
