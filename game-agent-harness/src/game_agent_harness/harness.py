"""Single-player decision harness. No devices are opened at import time."""

import argparse
import asyncio
from pathlib import Path

from game_agent_harness.core.desktop import desktop
from game_agent_harness.core.loop import Loop
from game_agent_harness.core.memory import Sash
from game_agent_harness.core.prompt import load_prompt
from game_agent_harness.providers import PROVIDERS, create_provider, session
from game_agent_harness.tools import Tools
from game_agent_harness.video import video_source


async def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "--provider",
        choices=PROVIDERS,
        help="Default: Gemini Live, or infer the protocol from --base-url",
    )
    p.add_argument("--base-url", help="HTTP(S) or WS(S) API root including /v1")
    p.add_argument("--model")
    p.add_argument("--prompt", type=Path, help="Override the bundled system prompt")
    p.add_argument(
        "--region", type=int, nargs=4, metavar=("LEFT", "TOP", "WIDTH", "HEIGHT")
    )
    p.add_argument(
        "--video",
        default="screen",
        metavar="SOURCE",
        help="screen (default, primary display), none, camera:INDEX, file path or stream URL",
    )
    p.add_argument("--recent-frames", type=int, default=120)
    p.add_argument("--episodes", type=int, default=15)
    p.add_argument("--memory-mode", choices=("adaptive", "instant"), default="adaptive")
    p.add_argument("--mic", action="store_true")
    p.add_argument("--fps", type=float, default=5)
    p.add_argument(
        "--tick",
        type=float,
        default=0,
        help="Target interval between decision starts in seconds",
    )
    p.add_argument(
        "--ttl", type=float, default=3, help="Maximum observation age in seconds"
    )
    p.add_argument("--execute-app", help="Enable real input for a macOS game bundle ID")
    args = p.parse_args()
    if not 0 < args.fps <= 60 or not 0 <= args.tick <= 60 or not 0 < args.ttl <= 60:
        p.error("Invalid fps, tick or ttl")
    if args.region and min(args.region[2:]) <= 0:
        p.error("Region dimensions must be positive")
    if args.execute_app and not args.region:
        p.error("Execution requires a region")
    try:
        prompt = load_prompt(args.prompt)
        memory = Sash(
            args.recent_frames, args.episodes, instant=args.memory_mode == "instant"
        )
        api = create_provider(args.provider, args.base_url, args.model)
        api.memory = memory
        fps = min(args.fps, api.live_fps) if api.live_fps else args.fps
        frames = video_source(args.video, args.region, fps)
    except (ValueError, OSError) as exc:
        p.error(str(exc))
    tools = Tools(desktop(args.execute_app, args.region) if args.execute_app else None)
    async with session(api, prompt, tools):
        print(f"Session cache: {memory.start_cache()}", flush=True)
        loop = Loop(api, tools, args.ttl)
        print("Real input enabled" if tools.execute else "Simulation only", flush=True)
        if args.video == "screen" and not args.region:
            print(
                "Sharing the primary display. Use --region to crop or --video none for text only.",
                flush=True,
            )
        await loop.serve(frames, args.tick, args.mic)


def cli():
    asyncio.run(main())


if __name__ == "__main__":
    cli()
