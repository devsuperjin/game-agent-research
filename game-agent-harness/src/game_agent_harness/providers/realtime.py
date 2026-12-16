"""OpenAI-compatible Realtime WebSocket sessions."""

import json
from base64 import b64encode
from urllib.parse import urlencode

from websockets.asyncio.client import connect

from game_agent_harness.core.memory import Sash, Turn


class Realtime:
    schemes = ("ws", "wss")
    live_fps = None
    stream_audio = True
    rate = 24000

    def __init__(self, url, model, headers):
        self.url = url.rstrip("/") + "/realtime?" + urlencode({"model": model})
        self.headers = headers
        self.samples = 0
        self.memory = Sash()

    async def send(self, kind, **fields):
        await self.ws.send(json.dumps(dict(type=kind, **fields)))

    async def until(self, kind):
        while True:
            event = json.loads(await self.ws.recv())
            if event["type"] == "error":
                raise RuntimeError(event["error"])
            if event["type"] == kind:
                return event

    async def start(self, prompt, tools):
        self.ws = await connect(
            self.url, additional_headers=self.headers, proxy=None, max_size=4194304
        )
        await self.send(
            "session.update",
            session={
                "type": "realtime",
                "instructions": prompt,
                "output_modalities": ["text"],
                "tools": [dict(type="function", **t) for t in tools],
                "audio": {
                    "input": {
                        "format": {"type": "audio/pcm", "rate": 24000},
                        "turn_detection": None,
                    }
                },
            },
        )
        await self.until("session.updated")

    async def audio(self, pcm):
        await self.send(
            "input_audio_buffer.append", audio=b64encode(pcm).decode("ascii")
        )
        self.samples += len(pcm) // 2

    async def observe(self, text, image, pcm):
        if self.samples >= 2400:
            self.samples = 0
            await self.send("input_audio_buffer.commit")
        self.turn = Turn(text, image)
        parts = []
        for episode in self.memory.refresh():
            parts.append(
                {
                    "type": "input_text",
                    "text": "Historical evidence only: " + episode.evidence(),
                }
            )
            if episode.image:
                parts.append(
                    {
                        "type": "input_image",
                        "image_url": "data:image/jpeg;base64,"
                        + b64encode(episode.image).decode("ascii"),
                    }
                )
        parts.append({"type": "input_text", "text": self.memory.prompt(text)})
        if image:
            parts.append(
                {
                    "type": "input_image",
                    "image_url": "data:image/jpeg;base64,"
                    + b64encode(image).decode("ascii"),
                }
            )
        await self.send(
            "conversation.item.create",
            item={"type": "message", "role": "user", "content": parts},
        )

    async def generate(self):
        await self.send("response.create")
        response = (await self.until("response.done"))["response"]
        if response["status"] != "completed":
            raise RuntimeError("Incomplete response")
        calls = []
        for item in response["output"]:
            if item["type"] == "function_call":
                calls.append(
                    {
                        "id": item["call_id"],
                        "name": item["name"],
                        "arguments": item["arguments"],
                    }
                )
            elif item["type"] == "message":
                for part in item["content"]:
                    self.turn.commentary += part.get("text", "")
                    print("Commentary:", part.get("text", ""), flush=True)
        return calls

    async def result(self, call, output):
        await self.send(
            "conversation.item.create",
            item={
                "type": "function_call_output",
                "call_id": call["id"],
                "output": output,
            },
        )

        self.turn.record(call, output)

    async def finish_turn(self):
        self.memory.commit(self.turn)

    async def close(self):
        if hasattr(self, "ws"):
            await self.ws.close()
