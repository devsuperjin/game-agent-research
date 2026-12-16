"""OpenAI-compatible Chat Completions."""

import io
import wave
from base64 import b64encode

import httpx


def wav(pcm):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setparams((1, 2, 24000, 0, "NONE", "NONE"))
        out.writeframes(pcm)
    return b64encode(buf.getvalue()).decode("ascii")


class Chat:
    schemes = ("http", "https")
    live_fps = None
    stream_audio = False
    rate = 24000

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
                    "image_url": {
                        "url": "data:image/jpeg;base64,"
                        + b64encode(image).decode("ascii")
                    },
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
