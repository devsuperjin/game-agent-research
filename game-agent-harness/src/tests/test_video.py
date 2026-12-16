import asyncio
import io
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from PIL import Image

from game_agent_harness.core.loop import Loop
from game_agent_harness.providers import GeminiLive
from game_agent_harness.video import video_source


class VideoTests(unittest.IsolatedAsyncioTestCase):
    async def test_screen(self):
        with patch("mss.MSS") as factory:
            capture = factory.return_value.__enter__.return_value
            capture.grab.return_value.size = (8, 6)
            capture.grab.return_value.rgb = bytes(8 * 6 * 3)
            for region, expected in [
                (None, capture.primary_monitor),
                ([1, 2, 8, 6], {"left": 1, "top": 2, "width": 8, "height": 6}),
            ]:
                frames = video_source("screen", region, 5)
                _, jpeg = await anext(frames)
                await frames.aclose()
                capture.grab.assert_called_with(expected)
                self.assertEqual(Image.open(io.BytesIO(jpeg)).size, (8, 6))

    def test_source_selection(self):
        self.assertIsNone(video_source("none", None, 5))
        for source in ["none", "camera:0", "rtsp://localhost/test"]:
            with self.assertRaisesRegex(ValueError, "region"):
                video_source(source, [0, 0, 10, 10], 5)
        with self.assertRaisesRegex(ValueError, "region"):
            video_source("x11", None, 5)
        with self.assertRaisesRegex(ValueError, "region"):
            video_source("wayland", None, 5)
        with self.assertRaisesRegex(ValueError, "Wayland session"):
            video_source("wayland", [0, 0, 10, 10], 5)
        session = SimpleNamespace(frames=lambda fps: ("frames", fps))
        self.assertEqual(
            video_source("wayland", [0, 0, 10, 10], 5, session), ("frames", 5)
        )
        with self.assertRaises(ValueError):
            video_source("camera:abc", None, 5)
        with patch("game_agent_harness.video.decoded_frames") as decode:
            video_source("camera:0", None, 1)
            decode.assert_called_with(["-f", "avfoundation", "-i", "0:none"], 1)
            video_source("rtsp://localhost/test", None, 3)
            decode.assert_called_with(["-i", "rtsp://localhost/test"], 3)

    async def test_x11_window(self):
        with patch("game_agent_harness.video.x11.frame", return_value=b"jpeg") as frame:
            frames = video_source("x11", [1, 2, 8, 6], 5)
            _, jpeg = await anext(frames)
            await frames.aclose()
        frame.assert_called_with([1, 2, 8, 6])
        self.assertEqual(jpeg, b"jpeg")

    async def test_gemini_drops_bursts(self):
        async def frames():
            for data in (b"first", b"second"):
                yield time.monotonic(), data

        api = AsyncMock(spec=GeminiLive, live_fps=1)
        await Loop(api, None, 3).video(frames())
        api.video.assert_awaited_once()
        self.assertEqual(api.video.await_args.args[1], b"first")

    async def test_video_cleanup(self):
        closed = asyncio.Event()

        async def source():
            try:
                yield 1, b"test"
                await asyncio.Event().wait()
            finally:
                closed.set()

        loop = Loop(AsyncMock(live_fps=None), None, 1)

        async def console():
            while not loop.latest:
                await asyncio.sleep(0)

        loop.console = console
        await asyncio.wait_for(loop.serve(source(), 0, False), 1)
        self.assertTrue(closed.is_set())

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg is optional")
    async def test_real_file_and_http_stream(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = folder / "test video.mp4"
        await asyncio.to_thread(
            subprocess.run,
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=160x90:rate=10:duration=0.6",
                "-c:v",
                "mpeg4",
                "-movflags",
                "+faststart",
                str(path),
            ],
            check=True,
        )
        data = path.read_bytes()

        async def server(reader, writer):
            await reader.readuntil(b"\r\n\r\n")
            writer.write(
                f"HTTP/1.1 200 OK\r\nContent-Length: {len(data)}\r\nContent-Type: video/mp4\r\nConnection: close\r\n\r\n".encode()
                + data
            )
            await writer.drain()
            writer.close()
            await writer.wait_closed()

        async with (
            asyncio.timeout(10),
            await asyncio.start_server(server, "127.0.0.1", 0) as srv,
        ):
            for source in (
                str(path),
                f"http://127.0.0.1:{srv.sockets[0].getsockname()[1]}/clip",
            ):
                images = [jpeg async for _, jpeg in video_source(source, None, 5)]
                self.assertEqual(len(images), 3)
                for jpeg in images:
                    image = Image.open(io.BytesIO(jpeg))
                    self.assertEqual(image.size, (160, 90))
                    image.load()
