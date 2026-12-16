"""Sample a file, camera or network stream without blocking model I/O."""

import asyncio
import time


async def decoded_frames(inputs: list[str], fps: float):
    # Select real frames only. Duplicating stalled input would defeat freshness checks.
    filters = (
        f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{1 / fps}-0.00001)',"
        "scale='min(1024,iw)':'min(1024,ih)':force_original_aspect_ratio=decrease"
    )
    try:
        process = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            *inputs,
            "-map",
            "0:v:0",
            "-an",
            "-vf",
            filters,
            "-fps_mode",
            "passthrough",
            "-c:v",
            "mjpeg",
            "-q:v",
            "4",
            "-f",
            "image2pipe",
            "pipe:1",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            limit=4 * 1024 * 1024,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("Install FFmpeg to use external video sources") from exc
    received = False
    try:
        while True:
            try:
                jpeg = await process.stdout.readuntil(b"\xff\xd9")
            except asyncio.IncompleteReadError as exc:
                if await process.wait() or exc.partial or not received:
                    raise RuntimeError(
                        "Video decoding failed. Check the input and device permissions."
                    ) from exc
                return
            received = True
            yield time.monotonic(), jpeg
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await process.communicate()
