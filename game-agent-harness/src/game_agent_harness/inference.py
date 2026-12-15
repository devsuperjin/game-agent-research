"""Two wire protocols with the same decision and tool-result interface."""

import base64
import io
import json
import wave
from urllib.parse import urlencode

import httpx
from websockets.asyncio.client import connect


def encode(data):
    return base64.b64encode(data).decode("ascii")


def wav(pcm):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setparams((1, 2, 24000, 0, "NONE", "NONE"))
        out.writeframes(pcm)
    return encode(buf.getvalue())


class Chat:
    def __init__(self, url, model, headers):
        self.client = httpx.AsyncClient(
            base_url=url.rstrip("/") + "/", headers=headers, trust_env=False, timeout=30
        )
        self.model = model
        self.history = []

    async def start(self, prompt, tools):
        self.prompt = prompt
        self.tools = [{"type": "function", "function": t} for t in tools]

    async def observe(self, text, image, pcm):
        parts = [{"type": "text", "text": text}]
        if image:
            parts.append(
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/jpeg;base64," + encode(image)},
                }
            )
        if pcm:
            parts.append(
                {
                    "type": "input_audio",
                    "input_audio": {"data": wav(pcm), "format": "wav"},
                }
            )
        self.history = self.history[-3:]
        if self.history:
            user = self.history[-1][0]
            user["content"] = user["content"][0]["text"]
        self.history.append([{"role": "user", "content": parts}])

    async def generate(self):
        messages = [{"role": "system", "content": self.prompt}]
        for turn in self.history:
            messages.extend(turn)
        response = await self.client.post(
            "chat/completions",
            json={"model": self.model, "messages": messages, "tools": self.tools},
        )
        response.raise_for_status()
        choice = response.json()["choices"][0]
        if choice["finish_reason"] not in ("stop", "tool_calls"):
            raise RuntimeError("Incomplete generation")
        msg = choice["message"]
        self.history[-1].append(msg)
        if msg.get("content"):
            print("Commentary:", msg["content"], flush=True)
        return [
            {
                "id": c["id"],
                "name": c["function"]["name"],
                "arguments": c["function"]["arguments"],
            }
            for c in msg.get("tool_calls") or []
        ]

    async def result(self, call, output):
        self.history[-1].append(
            {"role": "tool", "tool_call_id": call["id"], "content": output}
        )

    async def close(self):
        await self.client.aclose()


class Realtime:
    def __init__(self, url, model, headers):
        self.url = url.rstrip("/") + "/realtime?" + urlencode({"model": model})
        self.headers = headers
        self.samples = 0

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
        await self.send("input_audio_buffer.append", audio=encode(pcm))
        self.samples += len(pcm) // 2

    async def observe(self, text, image, pcm):
        if self.samples >= 2400:
            self.samples = 0
            await self.send("input_audio_buffer.commit")
        parts = [{"type": "input_text", "text": text}]
        if image:
            parts.append(
                {
                    "type": "input_image",
                    "image_url": "data:image/jpeg;base64," + encode(image),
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

    async def close(self):
        if hasattr(self, "ws"):
            await self.ws.close()
