# Minesweeper · Rule-based baseline

**2026-12-16** · [Benchmark selection](https://github.com/devsuperjin/game-agent-research/issues/1) · [Decision experiment](https://github.com/devsuperjin/game-agent-research/issues/7)

Can a simple policy play a complete board through the harness action tool?
This offline check uses Python 3.12, seeds 0–99, a 9 × 9 board with 10 hidden cells,
a safe center opening and a simulated 360 × 360 input surface. The policy reads
revealed numbers directly. It makes no API requests and has no access to hidden
positions. Its internal marks require no right-click support.

## Results

| Boards | Won | Stalled | Lost | Reveal clicks |
| ---: | ---: | ---: | ---: | ---: |
| 100 | 63 | 37 | 0 | 1,355 |

All clicks reached the requested cell. A stall means the two local rules ran
out of moves. More advanced deductions may still be possible. These are
development boards, with no held-out set or model scores. This run does not
test screen perception, physical input or inference latency.

## Reproduce

Run from the repository root. The test uses the harness environment and imports
the same board implementation as the Tkinter game.

```sh
uv run --project game-agent-harness --locked python - <<'PY'
import asyncio, contextlib, io, json
from collections import Counter
from games.minesweeper.minesweeper import Board, CENTER, neighbors
from game_agent_harness.tools import Tools

async def play(seed):
    board = Board(seed)
    marks, clicks = set(), []

    def click(action):
        cell = round(action.y * 359) // 40 * 9 + round(action.x * 359) // 40
        clicks.append(cell)
        board.play(cell)

    tools = Tools(click)
    while board.status == "playing":
        safe = set() if board.visible else {CENTER}
        previous = len(marks)
        for cell, number in board.visible.items():
            around = neighbors(cell)
            unknown = around - board.visible.keys() - marks
            remaining = number - len(around & marks)
            if remaining == 0:
                safe.update(unknown)
            elif remaining == len(unknown):
                marks.update(unknown)
        if not safe:
            if len(marks) > previous:
                continue
            return "stalled", len(clicks)
        target = min(safe)
        args = dict(kind="click", x=(target % 9 + .5) / 9, y=(target // 9 + .5) / 9)
        call = dict(id=str(len(clicks)), name="actions", arguments=json.dumps(args))
        result = await tools.dispatch(call, lambda: True)
        assert json.loads(result)["status"] == "executed" and clicks[-1] == target
    return board.status, len(clicks)

async def main():
    with contextlib.redirect_stdout(io.StringIO()):
        runs = [await play(seed) for seed in range(100)]
    print(Counter(status for status, _ in runs), sum(n for _, n in runs))

asyncio.run(main())
PY
```

## Decision

Keep this as a control for input mapping. For a model comparison, reserve fresh
seeds and give both players equivalent observations. Score recognition errors,
invalid clicks and unresolved boards separately.
