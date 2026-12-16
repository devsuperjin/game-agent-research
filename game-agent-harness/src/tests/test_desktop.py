import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from game_agent_harness.core.desktop import desktop


class DesktopTests(unittest.IsolatedAsyncioTestCase):
    def test_platform_dispatch(self):
        with (
            patch.object(sys, "platform", "win32"),
            self.assertRaisesRegex(ValueError, "win32"),
        ):
            desktop("app", [0, 0, 10, 10])
        for platform, name in (("darwin", "macos"), ("linux", "linux")):
            bind = SimpleNamespace(
                desktop=lambda app, region, name=name: (name, app, region)
            )
            module = f"game_agent_harness.core.desktop.{name}"
            with (
                patch.object(sys, "platform", platform),
                patch.dict(sys.modules, {module: bind}),
            ):
                self.assertEqual(
                    desktop("app", [0, 0, 10, 10]), (name, "app", [0, 0, 10, 10])
                )

    def test_wayland_dispatch(self):
        bind = SimpleNamespace(
            desktop=lambda app, region, session: (app, region, session)
        )
        session = object()
        with (
            patch.object(sys, "platform", "win32"),
            patch.dict(sys.modules, {"game_agent_harness.core.desktop.wayland": bind}),
        ):
            self.assertEqual(
                desktop("app", [0, 0, 10, 10], session),
                ("app", [0, 0, 10, 10], session),
            )

    async def test_wayland_action_mapping(self):
        from game_agent_harness.core.desktop.wayland import desktop as wayland

        class Session:
            def __init__(self):
                self.calls = []

            async def pointer(self, x, y):
                self.calls.append(("pointer", x, y))

            async def click(self):
                self.calls.append(("click",))

            async def tap(self, keysym):
                self.calls.append(("tap", keysym))

        session = Session()
        execute = wayland("Minesweeper", [10, 20, 101, 51], session)

        def action(**data):
            return SimpleNamespace(**data)

        await execute(action(kind="click", x=0.5, y=0.5))
        await execute(action(kind="move", x=0, y=1))
        await execute(action(kind="tap", key="space"))
        self.assertEqual(
            session.calls,
            [
                ("pointer", 50, 25),
                ("click",),
                ("pointer", 0, 50),
                ("tap", 0x20),
            ],
        )
