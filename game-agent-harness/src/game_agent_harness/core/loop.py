"""Coordinate observations, decisions, tool calls and session tasks."""

import asyncio
import json
import sys
import time
from collections import deque
from contextlib import aclosing

from game_agent_harness.gemini_live import GeminiLive
from game_agent_harness.inference import Realtime
from game_agent_harness.video import Frames


class Loop:
    def __init__(self, api, tools, ttl):
        self.api, self.tools, self.ttl = api, tools, ttl
        self.latest = None
        self.video_ended = False
        self.chunks = deque(maxlen=100)
        self.revision = 0
        self.lines = []
        self.ready = asyncio.Event()

    def text(self, line):
        self.revision += 1
        self.lines.append(line)
        self.ready.set()

    async def video(self, frames: Frames):
        next_send = 0.0
        async with aclosing(frames):
            async for stamp, image in frames:
                if isinstance(self.api, GeminiLive):
                    # Drop bursts from buffered streams instead of replaying old frames.
                    if next_send - time.monotonic() > 0.1:
                        continue
                    await asyncio.sleep(max(0, next_send - time.monotonic()))
                    next_send = time.monotonic() + 1
                    await self.api.video(stamp, image)
                else:
                    self.latest = (stamp, image)
        self.video_ended = True
        print("Video ended. Use /quit to exit.", flush=True)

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

        def fresh():
            return revision == self.revision and time.monotonic() - stamp <= self.ttl

        await self.api.observe(text, image, pcm)
        acted = False
        for call in await self.api.generate():
            is_action = call["name"] in self.tools.action_names
            if acted and is_action:
                output = json.dumps({"error": "Only one action per observation"})
            else:
                output = await self.tools.dispatch(call, fresh)
                acted |= is_action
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

    async def run(self, tick, has_video):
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
            while has_video and (not self.latest or self.latest[0] == previous):
                if self.video_ended:
                    return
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

    async def serve(self, frames: Frames | None, tick: float, mic: bool):
        """Run source, model and console tasks together until the console exits."""
        has_video = frames is not None
        async with asyncio.TaskGroup() as group:
            if isinstance(self.api, GeminiLive):
                tasks = [
                    group.create_task(self.api.receive(self, has_video)),
                    group.create_task(self.api.prompts(self, tick, has_video)),
                ]
            else:
                tasks = [group.create_task(self.run(tick, has_video))]
            if frames is not None:
                tasks.append(group.create_task(self.video(frames)))
            if mic:
                tasks.append(group.create_task(self.microphone()))
            await self.console()
            for task in tasks:
                task.cancel()
