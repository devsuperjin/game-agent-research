"""Drive the game-harness CLI through Minesweeper on a native Wayland window."""

import argparse
import asyncio
import contextlib
import io
import json
import time
from pathlib import Path

from PIL import Image

from game_agent_harness.core.wayland import Wayland

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "game-agent-harness"

GOAL = (
    "Goal: win this Minesweeper game. The attached image is exactly the 9x9 board "
    "(80 px cells). Reveal all 71 safe cells without clicking a mine. Each revealed "
    "number counts mines in its 8 neighboring cells. Use the actions tool with "
    '{"kind":"click","x":...,"y":...}; x and y are normalized 0..1 from the top-left '
    "corner. Cell (row r, col c) center is x=(c+0.5)/9, y=(r+0.5)/9. The green cell "
    "with + is the safe starting center: click it first. The center and its 8 "
    "neighbors never contain mines. A small mouse cursor arrow may appear in the "
    "image; ignore it. There are 10 mines; remember deduced mines mentally (flagging "
    "is unavailable). Use standard Minesweeper deduction: a revealed number equal to "
    "the count of adjacent hidden cells marks all of them as mines; then use nearby "
    "numbers to find hidden cells that must be safe. Think briefly, then make exactly "
    "one click with the actions tool now."
)
CONTINUE = (
    "Continue: analyze the current board and make your next click with the actions "
    "tool. One click only."
)
NO_TOOL = (
    "No action was executed. Use the actions tool to click one suitable hidden cell "
    "now. One click only."
)
FAILED = (
    "The previous action failed. Analyze the current board and try one click with the "
    "actions tool. One click only."
)
UNCHANGED = (
    "Your recent click did not change the board. Choose a different hidden cell and "
    "make one click with the actions tool. One click only."
)


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


async def read_output(stream, log_path, lines):
    with log_path.open("a") as handle:
        while raw := await stream.readline():
            text = raw.decode().rstrip("\n")
            handle.write(text + "\n")
            handle.flush()
            lines.put_nowait(text)


def handle_line(line):
    if '"tool"' in line or '"decision_ms"' in line or line.startswith("Commentary:"):
        log("HARNESS " + line[:1200])


def parse_board(jpeg):
    im = Image.open(io.BytesIO(jpeg)).convert("RGB")
    px = im.load()
    cell = im.width / 9
    revealed = dark = red = 0
    rows = []
    for r in range(9):
        row = ""
        for c in range(9):
            pts = [
                px[int(c * cell + cell * fx), int(r * cell + cell * fy)]
                for fx in (0.15, 0.25)
                for fy in (0.15, 0.25)
            ]
            avg = [sum(p[i] for p in pts) / len(pts) for i in range(3)]
            if avg[0] > avg[1] + 40 and avg[0] > avg[2] + 40 and avg[0] < 230:
                red += 1
                row += "*"
            elif sum(avg) / 3 > 150:
                revealed += 1
                row += "."
            else:
                dark += 1
                row += "#"
        rows.append(row)
    status = "lost" if red else ("won" if revealed == 71 and dark == 10 else "playing")
    return status, {"revealed": revealed, "hidden": dark, "red": red}, rows


async def snapshot(region):
    session = await Wayland.open(region)
    try:
        frames = session.frames(1)
        try:
            _, jpeg = await asyncio.wait_for(anext(frames), 5)
        finally:
            await frames.aclose()
        return jpeg
    finally:
        await session.close()


async def wait_decision(proc, cache_dir, turn, timeout, lines):
    target = cache_dir / f"{turn + 1:08d}.json"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        while not lines.empty():
            handle_line(lines.get_nowait())
        if target.exists() and target.stat().st_size > 0:
            await asyncio.sleep(0.15)
            while not lines.empty():
                handle_line(lines.get_nowait())
            return "done"
        if proc.returncode is not None:
            return "exited"
        await asyncio.sleep(0.25)
    return "timeout"


async def main(args):
    args.log.parent.mkdir(parents=True, exist_ok=True)
    args.log.write_text("")
    jpeg = await snapshot(args.region)
    status, cells, grid = parse_board(jpeg)
    log(f"initial board status={status} cells={cells}")
    log("initial grid:\n" + "\n".join(grid))

    cmd = [
        "uv",
        "run",
        "--locked",
        "game-harness",
        "--provider",
        "chat",
        "--base-url",
        args.base_url,
        "--model",
        args.model,
        "--timeout",
        f"{args.timeout:g}",
        "--ttl",
        f"{args.ttl:g}",
        "--video",
        "wayland",
        "--region",
        *[str(v) for v in args.region],
        "--execute-app",
        "Minesweeper",
    ]
    log("CMD " + " ".join(cmd))
    start = time.monotonic()
    turns = 0
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=HARNESS,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    lines = asyncio.Queue()
    reader = asyncio.create_task(read_output(proc.stdout, args.log, lines))
    try:
        cache_dir = None
        deadline = time.monotonic() + 30
        ready = False
        while time.monotonic() < deadline and not ready:
            while not lines.empty():
                line = lines.get_nowait()
                log("START " + line)
                if line.startswith("Session cache: "):
                    cache_dir = Path(line.removeprefix("Session cache: ").strip())
                if "Real input enabled" in line:
                    ready = True
                if "Simulation only" in line:
                    raise RuntimeError("Harness started in simulation mode")
            if proc.returncode is not None:
                raise RuntimeError("Harness exited before ready")
            await asyncio.sleep(0.2)
        if not ready or cache_dir is None:
            raise RuntimeError("Harness did not start")
        # Drain the focus warning printed right after "Real input enabled".
        await asyncio.sleep(0.3)
        while not lines.empty():
            log("START " + lines.get_nowait())

        unchanged = 0
        prompt = GOAL
        previous_grid = grid
        while turns < args.max_turns and status == "playing":
            log(
                f"--- turn {turns + 1} send prompt "
                f"(elapsed {time.monotonic() - start:.0f}s)"
            )
            proc.stdin.write((prompt + "\n").encode())
            await proc.stdin.drain()
            t0 = time.monotonic()
            outcome = await wait_decision(
                proc, cache_dir, turns, args.timeout + 60, lines
            )
            took = time.monotonic() - t0
            entry = json.loads((cache_dir / f"{turns + 1:08d}.json").read_text())
            commentary = entry.get("commentary", "")
            tools = entry.get("tools", [])
            log(
                f"--- turn {turns + 1} outcome={outcome} took={took:.1f}s "
                f"commentary={commentary[:600]!r} tools={json.dumps(tools)[:800]}"
            )
            if outcome != "done":
                log(f"decision failed: {outcome}")
                break
            turns += 1
            latest = None
            for attempt in range(6):
                await asyncio.sleep(0.8 if attempt == 0 else 0.5)
                try:
                    jpeg = await snapshot(args.region)
                except (OSError, RuntimeError, TimeoutError) as exc:
                    log(f"board capture failed: {exc}")
                    break
                latest = parse_board(jpeg)
                status, cells, grid = latest
                if grid != previous_grid or status != "playing":
                    break
            if latest is None:
                log("board capture failed")
                break
            status, cells, grid = latest
            changed = grid != previous_grid
            unchanged = 0 if changed else unchanged + 1
            log(f"board status={status} cells={cells} changed={changed}")
            log("grid:\n" + "\n".join(grid))
            previous_grid = grid
            if status != "playing":
                break
            if not tools:
                prompt = NO_TOOL
            elif any("error" in str(t.get("output", "")) for t in tools):
                prompt = FAILED
            elif unchanged >= 2:
                prompt = UNCHANGED
            else:
                prompt = CONTINUE
    finally:
        log(
            f"FINAL status={status} turns={turns} elapsed={time.monotonic() - start:.0f}s"
        )
        try:
            if proc.stdin is not None:
                proc.stdin.write(b"/quit\n")
                await proc.stdin.drain()
                proc.stdin.close()
            await asyncio.wait_for(proc.wait(), 10)
        except (OSError, TimeoutError):
            with contextlib.suppress(OSError):
                proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), 5)
            except TimeoutError:
                with contextlib.suppress(OSError):
                    proc.kill()
                await proc.wait()
        reader.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await reader
        log("driver exit")


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument(
        "--region",
        type=int,
        nargs=4,
        metavar=("LEFT", "TOP", "WIDTH", "HEIGHT"),
        default=[165, 237, 720, 720],
    )
    parser.add_argument("--max-turns", type=int, default=25)
    parser.add_argument("--timeout", type=float, default=1200)
    parser.add_argument("--ttl", type=float, default=1500)
    parser.add_argument(
        "--log",
        type=Path,
        default=ROOT / ".runtime" / "wayland_minesweeper_harness.log",
    )
    return parser.parse_args()


if __name__ == "__main__":
    asyncio.run(main(parse_args()))
