"""Default desktop video source."""

import asyncio
import io
import time


def frame(region):
    import mss
    from PIL import Image

    with mss.MSS() as capture:
        shot = capture.grab(
            dict(zip(("left", "top", "width", "height"), region))
            if region
            else capture.primary_monitor
        )
        image = Image.frombytes("RGB", shot.size, shot.rgb)
    image.thumbnail((1024, 1024))
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=80)
    return buf.getvalue()


async def screenshots(region, fps):
    while True:
        stamp = time.monotonic()
        yield stamp, await asyncio.to_thread(frame, region)
        await asyncio.sleep(max(0, 1 / fps - (time.monotonic() - stamp)))
