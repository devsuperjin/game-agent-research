"""Video sources yield monotonic capture times and JPEG bytes."""

from collections.abc import AsyncGenerator
from pathlib import Path
from urllib.parse import urlsplit

from .ffmpeg import decoded_frames
from .screen import screenshots

Frames = AsyncGenerator[tuple[float, bytes], None]


def video_source(source: str, region: list[int] | None, fps: float) -> Frames | None:
    if source != "screen" and region is not None:
        raise ValueError("--region requires --video screen")
    if source == "none":
        return None
    if source == "screen":
        return screenshots(region, fps)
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
            "Expected screen, none, camera:INDEX, a video file or a stream URL"
        )
    return decoded_frames(["-re", "-i", str(path.resolve())], fps)
