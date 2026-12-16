"""Capture an X11 window region when desktop capture is unavailable."""

import asyncio
import io
import time


def frame(region):
    from PIL import Image
    from Xlib import X, display

    left, top, width, height = region
    conn = display.Display()
    try:
        root = conn.screen().root
        clients = root.get_full_property(
            conn.intern_atom("_NET_CLIENT_LIST_STACKING"), X.AnyPropertyType
        )
        if not clients:
            raise RuntimeError("Window manager does not expose client windows")
        for wid in reversed(clients.value):
            window = conn.create_resource_object("window", wid)
            geometry = window.get_geometry()
            origin = root.translate_coords(window, 0, 0)
            if (
                origin.x <= left
                and origin.y <= top
                and left + width <= origin.x + geometry.width
                and top + height <= origin.y + geometry.height
            ):
                shot = window.get_image(
                    left - origin.x,
                    top - origin.y,
                    width,
                    height,
                    X.ZPixmap,
                    0xFFFFFFFF,
                )
                image = Image.frombytes(
                    "RGB", (width, height), shot.data, "raw", "BGRX"
                )
                image.thumbnail((1024, 1024))
                buf = io.BytesIO()
                image.save(buf, "JPEG", quality=80)
                return buf.getvalue()
        raise RuntimeError("No X11 window covers the capture region")
    finally:
        conn.close()


async def windows(region, fps):
    while True:
        stamp = time.monotonic()
        yield stamp, await asyncio.to_thread(frame, region)
        await asyncio.sleep(max(0, 1 / fps - (time.monotonic() - stamp)))
