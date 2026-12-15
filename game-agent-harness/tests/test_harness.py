import asyncio
import json
import time
import unittest
from unittest.mock import AsyncMock

from websockets.asyncio.server import serve

from game_agent_harness.harness import Loop, Tools
from game_agent_harness.inference import Chat, Realtime


def call(name, args, uid):
    return {"name": name, "arguments": json.dumps(args), "id": uid}


intent = call("intension_output", {"intent": "Explore"}, "i")
action = call("actions", {"kind": "tap", "key": "w"}, "a")


class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_chat(self):
        requests = []

        async def server(reader, writer):
            header = await reader.readuntil(b"\r\n\r\n")
            size = int(header.lower().split(b"content-length: ")[1].splitlines()[0])
            requests.append((header, json.loads(await reader.readexactly(size))))
            c = (intent, action)[len(requests) - 1]
            msg = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": c["id"],
                        "type": "function",
                        "function": {"name": c["name"], "arguments": c["arguments"]},
                    }
                ],
            }
            body = json.dumps(
                {"choices": [{"finish_reason": "tool_calls", "message": msg}]}
            ).encode()
            writer.write(
                f"HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
                + body
            )
            await writer.drain()
            writer.close()

        async with await asyncio.start_server(server, "127.0.0.1", 0) as srv:
            api = Chat(
                f"http://127.0.0.1:{srv.sockets[0].getsockname()[1]}/v1", "test", {}
            )
            tools = Tools()
            await api.start("prompt", tools.declarations())
            loop = Loop(api, tools, 5)
            loop.latest = (time.monotonic(), b"frame")
            loop.chunks.append(bytes(4800))
            loop.text("go")
            try:
                await loop.decide()
            finally:
                await api.close()
            self.assertIn(b"POST /v1/chat/completions ", requests[0][0])
            messages = requests[1][1]["messages"]
            self.assertEqual(messages[0]["content"], "prompt")
            self.assertEqual(
                [x["type"] for x in messages[1]["content"]],
                ["text", "image_url", "input_audio"],
            )
            self.assertEqual(messages[-1]["tool_call_id"], "i")
            self.assertIn("simulated", api.history[-1][-1]["content"])

    async def test_ws(self):
        events = []

        async def server(ws):
            async for raw in ws:
                event = json.loads(raw)
                events.append(event)
                if event["type"] == "session.update":
                    await ws.send('{"type":"session.updated"}')
                if event["type"] == "response.create":
                    items = [
                        {
                            "type": "function_call",
                            "call_id": c["id"],
                            "name": c["name"],
                            "arguments": c["arguments"],
                        }
                        for c in (intent, action)
                    ]
                    await ws.send(
                        json.dumps(
                            {
                                "type": "response.done",
                                "response": {"status": "completed", "output": items},
                            }
                        )
                    )

        async with serve(server, "127.0.0.1", 0) as srv:
            api = Realtime(
                f"ws://127.0.0.1:{srv.sockets[0].getsockname()[1]}/v1", "test", {}
            )
            tools = Tools()
            await api.start("prompt", tools.declarations())
            await api.audio(bytes(4800))
            loop = Loop(api, tools, 5)
            loop.latest = (time.monotonic(), b"frame")
            await loop.decide()
            await api.close()
        self.assertEqual(events[2]["type"], "input_audio_buffer.commit")
        self.assertEqual(events[3]["item"]["content"][1]["type"], "input_image")
        self.assertEqual([e["item"]["call_id"] for e in events[-2:]], ["i", "a"])
        self.assertIn("simulated", events[-1]["item"]["output"])

    async def test_stale_and_interrupted(self):
        for interrupt in (True, False):
            out = []
            api = AsyncMock()
            loop = Loop(api, Tools(out.append), 1)
            if interrupt:
                loop.text("stop")

                async def generate(loop=loop):
                    loop.text("new goal")
                    return [intent, action]

                api.generate.side_effect = generate
            else:
                loop.latest = (time.monotonic() - 5, b"old")
                api.generate.return_value = [intent, action]
            await loop.decide()
            self.assertFalse(out)
            self.assertIn("expired", api.result.await_args.args[1])

    async def test_gate(self):
        out = []
        sync = AsyncMock(return_value=False)
        tools = Tools(out.append, sync)
        for c in (
            action,
            intent,
            action,
            call("actions", {"kind": "click", "x": 2, "y": 0}, "b"),
        ):
            self.assertIn("error", await tools.dispatch(c, lambda: True))
        self.assertFalse(out)
        sync.assert_awaited_once_with("Explore")

    async def test_latest_frame(self):
        api = AsyncMock()
        loop = Loop(api, Tools(), 1)
        loop.latest = (time.monotonic(), b"first")

        async def generate():
            if api.generate.await_count == 1:
                loop.latest = (time.monotonic(), b"obsolete")
                await asyncio.sleep(0.01)
                loop.latest = (time.monotonic(), b"latest")
            else:
                raise asyncio.CancelledError
            return []

        api.generate.side_effect = generate
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(loop.run(0.001, True), 1)
        self.assertEqual(
            [entry.args[1] for entry in api.observe.await_args_list],
            [b"first", b"latest"],
        )

    async def test_gemini_live(self):
        from unittest.mock import patch

        from websockets.asyncio.client import connect

        from game_agent_harness.gemini_live import GeminiLive

        events = []
        generating = asyncio.Event()
        done = asyncio.Event()

        async def server(ws):
            async for raw in ws:
                event = json.loads(raw)
                events.append(event)
                if "setup" in event:
                    await ws.send('{"setupComplete":{}}')
                if "client_content" in event:
                    generating.set()
                if "audio" in event.get("realtime_input", {}):
                    calls = [
                        {
                            "id": c["id"],
                            "name": c["name"],
                            "args": json.loads(c["arguments"]),
                        }
                        for c in (intent, action)
                    ]
                    await ws.send(json.dumps({"toolCall": {"functionCalls": calls}}))
                if "tool_response" in event:
                    await ws.send('{"serverContent":{"turnComplete":true}}')
                    done.set()

        api = GeminiLive("gemini-4-live", "local-test")
        tools = Tools()
        loop = Loop(api, tools, 5)
        async with serve(server, "127.0.0.1", 0) as srv:
            url = f"ws://127.0.0.1:{srv.sockets[0].getsockname()[1]}"
            with patch(
                "google.genai.live.ws_connect", return_value=connect(url, proxy=None)
            ):
                async with asyncio.timeout(5):
                    await api.start("test prompt", tools.declarations())
                    tasks = [
                        asyncio.create_task(api.receive(loop, True)),
                        asyncio.create_task(api.prompts(loop, 0, True)),
                    ]
                    try:
                        await api.video(time.monotonic(), b"first")
                        loop.text("go")
                        await generating.wait()
                        await api.video(time.monotonic(), b"second")
                        await api.audio(bytes(1280))
                        await done.wait()
                    finally:
                        for t in tasks:
                            t.cancel()
                        await asyncio.gather(*tasks, return_exceptions=True)
                        await api.close()
        self.assertEqual(len(events[0]["setup"]["tools"][0]["functionDeclarations"]), 2)
        self.assertIn("video", events[3]["realtime_input"])
        results = events[-1]["tool_response"]["functionResponses"]
        self.assertEqual(results[-1]["response"]["status"], "simulated")
