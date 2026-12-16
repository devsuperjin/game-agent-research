"""Single-player decision harness. No devices are opened at import time."""

import argparse
import asyncio
import os
from pathlib import Path

from game_agent_harness.core.loop import Loop
from game_agent_harness.gemini_live import GeminiLive
from game_agent_harness.inference import Chat, Realtime
from game_agent_harness.tools import Tools
from game_agent_harness.video import video_source


def desktop(app, region):
    from AppKit import NSWorkspace
    from pynput import keyboard, mouse

    kb, pointer = keyboard.Controller(), mouse.Controller()
    left, top, width, height = region

    def execute(action):
        if (
            NSWorkspace.sharedWorkspace().frontmostApplication().bundleIdentifier()
            != app
        ):
            raise RuntimeError("Game is not in focus")
        if action.kind == "tap":
            kb.tap(getattr(keyboard.Key, action.key, action.key))
        else:
            pointer.position = (
                left + round(action.x * (width - 1)),
                top + round(action.y * (height - 1)),
            )
            if action.kind == "click":
                pointer.click(mouse.Button.left)

    return execute


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", help="HTTP(S) or WS(S) API root including /v1")
    p.add_argument("--model")
    p.add_argument(
        "--prompt", type=Path, default=Path(__file__).with_name("system.txt")
    )
    p.add_argument(
        "--region", type=int, nargs=4, metavar=("LEFT", "TOP", "WIDTH", "HEIGHT")
    )
    p.add_argument(
        "--video",
        default="screen",
        metavar="SOURCE",
        help="screen (default, primary display), none, camera:INDEX, file path or stream URL",
    )
    p.add_argument("--mic", action="store_true")
    p.add_argument("--fps", type=float, default=5)
    p.add_argument(
        "--tick",
        type=float,
        default=0,
        help="Target interval between decision starts in seconds",
    )
    p.add_argument(
        "--ttl", type=float, default=3, help="Maximum observation age in seconds"
    )
    p.add_argument("--execute-app", help="Enable real input for a macOS game bundle ID")
    args = p.parse_args()
    if not 0 < args.fps <= 60 or not 0 <= args.tick <= 60 or not 0 < args.ttl <= 60:
        p.error("Invalid fps, tick or ttl")
    if args.region and min(args.region[2:]) <= 0:
        p.error("Region dimensions must be positive")
    if args.execute_app and not args.region:
        p.error("Execution requires a region")
    try:
        fps = min(args.fps, 1) if not args.base_url else args.fps
        frames = video_source(args.video, args.region, fps)
    except ValueError as exc:
        p.error(str(exc))
    if not args.base_url:
        if not os.getenv("GEMINI_API_KEY"):
            p.error("Set GEMINI_API_KEY or supply --base-url and --model")
        api = GeminiLive(args.model or "gemini-4-live", os.environ["GEMINI_API_KEY"])
    elif not args.model:
        p.error("--base-url requires --model")
    elif args.base_url.startswith(("ws://", "wss://")):
        backend = Realtime
    elif args.base_url.startswith(("http://", "https://")):
        backend = Chat
    else:
        p.error("Expected an HTTP or WebSocket URL")
    tools = Tools(desktop(args.execute_app, args.region) if args.execute_app else None)
    if args.base_url:
        key = os.getenv("HARNESS_API_KEY")
        api = backend(
            args.base_url, args.model, {"Authorization": "Bearer " + key} if key else {}
        )
    loop = Loop(api, tools, args.ttl)
    try:
        async with asyncio.timeout(15):
            await api.start(
                args.prompt.read_text(encoding="utf-8"), tools.declarations()
            )
        print("Real input enabled" if tools.execute else "Simulation only", flush=True)
        if args.video == "screen" and not args.region:
            print(
                "Sharing the primary display. Use --region to crop or --video none for text only.",
                flush=True,
            )
        await loop.serve(frames, args.tick, args.mic)
    finally:
        await api.close()


def cli():
    asyncio.run(main())


if __name__ == "__main__":
    cli()
