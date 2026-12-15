"""Single-player decision harness. No devices are opened at import time."""

import argparse
import asyncio
import io
import json
import os
import sys
import time
from collections import deque
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from game_agent_harness.gemini_live import GeminiLive
from game_agent_harness.inference import Chat, Realtime


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Intent(Arguments):
    intent: str = Field(min_length=1, max_length=500, pattern=r"\S")


class Action(Arguments):
    kind: Literal["tap", "move", "click"]
    key: Literal["w", "a", "s", "d", "up", "down", "left", "right", "space"] | None = (
        None
    )
    x: float | None = Field(None, ge=0, le=1)
    y: float | None = Field(None, ge=0, le=1)

    def model_post_init(self, context):
        if self.kind == "tap":
            if not self.key or self.x is not None or self.y is not None:
                raise ValueError("Tap needs only a key")
        elif self.key is not None or self.x is None or self.y is None:
            raise ValueError("Mouse needs only x and y")


class Tools:
    def __init__(self, execute=None, synchronize=None):
        self.execute = execute
        self.synchronize = synchronize
        self.pending = None
        self.registry = {}
        self.seen = set()
        self.register(
            "intension_output", "Declare one goal before acting.", Intent, self.intent
        )
        self.register(
            "actions",
            "Tap a key or move/left-click using normalized x,y from top left.",
            Action,
            self.action,
        )

    def register(self, name, description, schema, handler):
        if name in self.registry:
            raise ValueError(name)
        self.registry[name] = description, schema, handler

    def declarations(self):
        return [
            {
                "name": name,
                "description": desc,
                "parameters": schema.model_json_schema(),
            }
            for name, (desc, schema, _) in self.registry.items()
        ]

    async def intent(self, data):
        self.pending = None
        if self.synchronize:
            async with asyncio.timeout(2):
                if await self.synchronize(data.intent) is not True:
                    return {"error": "Decision rejected"}
        self.pending = (data.intent, time.monotonic())
        return {"intent": data.intent}

    async def action(self, data):
        pending, self.pending = self.pending, None
        if not pending or time.monotonic() - pending[1] > 10:
            return {"error": "Declare a fresh intent first"}
        if self.execute:
            self.execute(data)
        return {
            "status": "executed" if self.execute else "simulated",
            "intent": pending[0],
        }

    async def dispatch(self, call, fresh):
        try:
            if not call["id"]:
                raise ValueError("Missing tool call ID")
            else:
                if call["id"] in self.seen:
                    raise ValueError("Duplicate call")
                self.seen.add(call["id"])
            _, schema, handler = self.registry[call["name"]]
            data = schema.model_validate_json(call["arguments"])
            if not fresh():
                raise ValueError("Observation expired")
            result = await handler(data)
        except (KeyError, ValueError, TypeError, RuntimeError, OSError) as exc:
            self.pending = None
            result = {"error": str(exc)[:300] or type(exc).__name__}
        print(
            json.dumps(
                {"tool": call["name"], "args": call["arguments"], "result": result}
            ),
            flush=True,
        )
        return json.dumps(result)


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


def frame(region):
    import mss
    from PIL import Image

    with mss.MSS() as capture:
        shot = capture.grab(dict(zip(("left", "top", "width", "height"), region)))
        image = Image.frombytes("RGB", shot.size, shot.rgb)
    image.thumbnail((1024, 1024))
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=80)
    return buf.getvalue()


class Loop:
    def __init__(self, api, tools, ttl):
        self.api, self.tools, self.ttl = api, tools, ttl
        self.latest = None
        self.chunks = deque(maxlen=100)
        self.revision = 0
        self.lines = []
        self.ready = asyncio.Event()

    def text(self, line):
        self.revision += 1
        self.lines.append(line)
        self.ready.set()

    async def video(self, region, fps):
        while True:
            stamp = time.monotonic()
            image = await asyncio.to_thread(frame, region)
            if isinstance(self.api, GeminiLive):
                await self.api.video(stamp, image)
                await asyncio.sleep(1 / min(fps, 1))
                continue
            self.latest = (stamp, image)
            await asyncio.sleep(max(0, 1 / fps - (time.monotonic() - stamp)))

    async def microphone(self):
        import sounddevice as sd

        rate = getattr(self.api, "rate", 24000)
        with sd.RawInputStream(samplerate=rate, channels=1, dtype="int16") as stream:
            while True:
                chunk, _ = await asyncio.to_thread(stream.read, rate // 25)
                if isinstance(self.api, (Realtime, GeminiLive)):
                    await self.api.audio(bytes(chunk))
                else:
                    self.chunks.append(bytes(chunk))

    async def decide(self):
        self.ready.clear()
        revision = self.revision
        started = time.monotonic()
        stamp, image = self.latest or (started, None)
        text = (
            "\n".join(self.lines)
            or "Review the current observation. Continue only if a goal is known."
        )
        self.lines.clear()
        pcm = b"".join(self.chunks)
        self.chunks.clear()
        self.tools.pending = None

        def fresh():
            return revision == self.revision and time.monotonic() - stamp <= self.ttl

        await self.api.observe(text, image, pcm)
        acted = False
        for _ in range(2):
            calls = await self.api.generate()
            if not calls:
                break
            for call in calls:
                if acted:
                    output = json.dumps({"error": "Only one action per observation"})
                else:
                    output = await self.tools.dispatch(call, fresh)
                    acted = call["name"] == "actions"
                print(
                    json.dumps(
                        {
                            "observation_ms": round((time.monotonic() - stamp) * 1000),
                            "decision_ms": round((time.monotonic() - started) * 1000),
                            "tool_id": call["id"],
                        }
                    ),
                    flush=True,
                )
                await self.api.result(call, output)
            if acted or not fresh() or not self.tools.pending:
                break

    async def run(self, tick, region):
        previous = None
        due = time.monotonic() + tick
        while True:
            if tick:
                try:
                    await asyncio.wait_for(
                        self.ready.wait(), max(0, due - time.monotonic())
                    )
                except TimeoutError:
                    pass
            else:
                await self.ready.wait()
            while region and (not self.latest or self.latest[0] == previous):
                await asyncio.sleep(0.01)
            previous = self.latest[0] if self.latest else None
            due = time.monotonic() + tick
            async with asyncio.timeout(30):
                await self.decide()

    async def console(self):
        reader = asyncio.StreamReader()
        transport, _ = await asyncio.get_running_loop().connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader), sys.stdin
        )
        try:
            while line := await reader.readline():
                text = line.decode().strip()
                if text == "/quit":
                    return
                self.text(text)
        finally:
            transport.close()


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
        async with asyncio.TaskGroup() as group:
            if isinstance(api, GeminiLive):
                tasks = [
                    group.create_task(api.receive(loop, args.region)),
                    group.create_task(api.prompts(loop, args.tick, args.region)),
                ]
            else:
                tasks = [group.create_task(loop.run(args.tick, args.region))]
            if args.region:
                tasks.append(group.create_task(loop.video(args.region, args.fps)))
            if args.mic:
                tasks.append(group.create_task(loop.microphone()))
            await loop.console()
            for task in tasks:
                task.cancel()
    finally:
        await api.close()


def cli():
    asyncio.run(main())


if __name__ == "__main__":
    cli()
