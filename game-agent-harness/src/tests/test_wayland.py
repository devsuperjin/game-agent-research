import io
import time
import unittest

from PIL import Image

from game_agent_harness.core.wayland import Wayland, capture_size, take_jpegs


class WaylandTests(unittest.IsolatedAsyncioTestCase):
    def test_capture_size(self):
        self.assertEqual(capture_size(720, 720), (720, 720))
        self.assertEqual(capture_size(3840, 2160), (1024, 576))
        self.assertEqual(capture_size(3, 4), (2, 4))

    def test_take_jpegs(self):
        images = []
        for color in ((255, 0, 0), (0, 255, 0)):
            out = io.BytesIO()
            Image.new("RGB", (32, 32), color).save(out, format="JPEG")
            images.append(out.getvalue())
        stream = b"junk" + images[0] + images[1]
        buffer = bytearray()
        frames = []
        for i in range(0, len(stream), 7):
            buffer.extend(stream[i : i + 7])
            frames.extend(take_jpegs(buffer))
        self.assertEqual(frames, images)

    async def test_frames_repeat_while_static(self):
        session = Wayland(None)
        session._latest = (time.monotonic(), b"jpeg")
        session._seq = 1
        frames = session.frames(50)
        first = await anext(frames)
        second = await anext(frames)
        self.assertEqual(first[1], b"jpeg")
        self.assertEqual(second[1], b"jpeg")
        self.assertGreater(second[0], first[0])
        session._closed = True
        session._ended = True
        with self.assertRaises(StopAsyncIteration):
            await anext(frames)
        await frames.aclose()
