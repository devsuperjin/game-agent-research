"""Continuous Gemini Live transport. The caller owns capture and tool execution."""

import asyncio
import json
import time
from contextlib import AsyncExitStack

from google import genai
from google.genai import types


class GeminiLive:
    schemes = ()
    live_fps = 1
    stream_audio = True
    rate = 16000

    def __init__(self, model, key):
        self.model, self.key = model, key
        self.stack = AsyncExitStack()
        self.busy = False
        self.frame_at = None
        self.started = None
        self.last_action = None
        self.revision = 0

    async def start(self, prompt, tools):
        config = types.LiveConnectConfig(
            system_instruction=prompt,
            response_modalities=["AUDIO"],
            output_audio_transcription={},
            tools=[
                {
                    "function_declarations": [
                        {
                            "name": t["name"],
                            "description": t["description"],
                            "parameters_json_schema": t["parameters"],
                        }
                        for t in tools
                    ]
                }
            ],
        )
        client = await self.stack.enter_async_context(
            genai.Client(api_key=self.key).aio
        )
        self.session = await self.stack.enter_async_context(
            client.live.connect(model=self.model, config=config)
        )

    async def close(self):
        await self.stack.aclose()

    async def audio(self, pcm):
        await self.session.send_realtime_input(
            audio=types.Blob(data=pcm, mime_type="audio/pcm;rate=16000")
        )

    async def video(self, stamp, jpeg):
        await self.session.send_realtime_input(
            video=types.Blob(data=jpeg, mime_type="image/jpeg")
        )
        self.frame_at = stamp

    async def prompts(self, loop, tick, has_video):
        previous = None
        while True:
            if tick:
                try:
                    await asyncio.wait_for(loop.ready.wait(), tick)
                except TimeoutError:
                    if self.busy or (has_video and previous == self.frame_at):
                        continue
            else:
                await loop.ready.wait()
            while has_video and self.frame_at is None:
                await asyncio.sleep(0.01)
            if self.busy:
                await asyncio.sleep(0.02)
                continue
            previous = self.frame_at
            self.started = time.monotonic()
            self.observed = self.frame_at or self.started
            self.revision = loop.revision
            self.busy = True
            text = (
                "\n".join(loop.lines)
                or "Review the frame. Continue only if a goal is known."
            )
            loop.lines.clear()
            loop.ready.clear()
            await self.session.send_client_content(
                turns=types.Content(role="user", parts=[types.Part(text=text)]),
                turn_complete=True,
            )

    async def receive(self, loop, has_video):
        while True:
            writing = False
            acted = False
            async for event in self.session.receive():
                if not self.busy:
                    self.started = time.monotonic()
                    self.observed = self.frame_at or self.started
                    self.revision = loop.revision
                    self.busy = True
                content = event.server_content
                if event.tool_call_cancellation:
                    loop.tools.seen.update(event.tool_call_cancellation.ids or [])
                if content and content.interrupted:
                    self.revision = -1
                    continue
                if content and content.output_transcription:
                    if not writing:
                        print("Commentary: ", end="")
                    print(content.output_transcription.text or "", end="", flush=True)
                    writing = True
                if not event.tool_call:
                    continue

                if writing:
                    print(flush=True)
                    writing = False

                def fresh():
                    return (
                        self.revision == loop.revision
                        and not loop.ready.is_set()
                        and time.monotonic() - self.observed <= loop.ttl
                        and (not has_video or self.frame_at is not None)
                    )

                results = []
                for fc in event.tool_call.function_calls:
                    call = {
                        "id": fc.id,
                        "name": fc.name,
                        "arguments": json.dumps(fc.args),
                    }
                    is_action = fc.name in loop.tools.action_names
                    if is_action and (
                        acted or (has_video and self.observed == self.last_action)
                    ):
                        result = {"error": "Only one action per observation"}
                    else:
                        result = json.loads(await loop.tools.dispatch(call, fresh))
                        if is_action and "error" not in result:
                            acted = True
                            self.last_action = self.observed
                    now = time.monotonic()
                    print(
                        json.dumps(
                            {
                                "tool_id": fc.id,
                                "decision_ms": round((now - self.started) * 1000),
                                "observation_ms": round((now - self.observed) * 1000),
                            }
                        ),
                        flush=True,
                    )
                    results.append(
                        types.FunctionResponse(id=fc.id, name=fc.name, response=result)
                    )
                await self.session.send_tool_response(function_responses=results)
            if writing:
                print(flush=True)
            self.busy = False
