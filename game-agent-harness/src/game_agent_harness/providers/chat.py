"""OpenAI-compatible Chat Completions."""

import io
import wave
from base64 import b64encode

import httpx

from game_agent_harness.core.memory import Sash, Turn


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

    def __init__(self, url, model, headers, timeout=30):
        self.client = httpx.AsyncClient(
            base_url=url.rstrip("/") + "/",
            headers=headers,
            trust_env=False,
            timeout=timeout,
        )
        self.model = model
        self.memory = Sash()

    async def start(self, prompt, tools):
        self.prompt = prompt
        self.tools = [{"type": "function", "function": t} for t in tools]

    async def observe(self, text, image, pcm):
        self.turn = Turn(text, image)
        self.pcm = pcm

    @staticmethod
    def user_message(text, image, pcm=None):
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
        return {"role": "user", "content": parts}

    async def generate(self):
        messages = [{"role": "system", "content": self.prompt}]
        for turn in self.memory.history():
            messages.append(self.user_message(turn.text, turn.image))
            assistant = {"role": "assistant", "content": turn.commentary or None}
            if turn.results:
                assistant["tool_calls"] = [
                    {
                        "type": "function",
                        "id": call["id"],
                        "function": {
                            "name": call["name"],
                            "arguments": call["arguments"],
                        },
                    }
                    for call, _ in turn.results
                ]
            if turn.commentary or turn.results:
                messages.append(assistant)
            for call, output in turn.results:
                messages.append(
                    {"role": "tool", "tool_call_id": call["id"], "content": output}
                )
        messages.append(
            self.user_message(
                self.memory.prompt(self.turn.text), self.turn.image, self.pcm
            )
        )
        self.pcm = None
        response = await self.client.post(
            "chat/completions",
            json={"model": self.model, "messages": messages, "tools": self.tools},
        )
        response.raise_for_status()
        choice = response.json()["choices"][0]
        if choice["finish_reason"] not in ("stop", "tool_calls"):
            raise RuntimeError("Incomplete generation")
        msg = choice["message"]
        self.turn.commentary = msg.get("content") or ""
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
        self.turn.record(call, output)

    async def finish_turn(self):
        self.memory.commit(self.turn)

    async def close(self):
        await self.client.aclose()
