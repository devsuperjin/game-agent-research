"""Video sources yield monotonic capture times and JPEG bytes."""

from collections.abc import AsyncGenerator
from pathlib import Path
from urllib.parse import urlsplit

from .ffmpeg import decoded_frames
from .screen import screenshots
from .x11 import windows

Frames = AsyncGenerator[tuple[float, bytes], None]


def video_source(
    source: str, region: list[int] | None, fps: float, wayland=None
) -> Frames | None:
    if source not in ("screen", "x11", "wayland") and region is not None:
        raise ValueError("--region requires --video screen, x11 or wayland")
    if source == "none":
        return None
    if source == "screen":
        return screenshots(region, fps)
    if source == "x11":
        if region is None:
            raise ValueError("--video x11 requires --region")
        return windows(region, fps)
    if source == "wayland":
        if region is None:
            raise ValueError("--video wayland requires --region")
        if wayland is None:
            raise ValueError("--video wayland requires a Wayland session")
        return wayland.frames(fps)
    if source.startswith("camera:"):
        index = source.removeprefix("camera:")
        if not index.isdecimal():
            raise ValueError("Expected camera:INDEX, for example camera:0")
        return decoded_frames(["-f", "avfoundation", "-i", f"{index}:none"], fps)
    url = urlsplit(source)
    if url.scheme in {"http", "https", "rtsp", "rtmp"} and url.hostname:
        return decoded_frames(["-i", source], fps)
    path = Path(source).expanduser()
    if not path.is_file():
        raise ValueError(
            "Expected screen, x11, wayland, none, camera:INDEX, a video file or a stream URL"
        )
    return decoded_frames(["-re", "-i", str(path.resolve())], fps)
