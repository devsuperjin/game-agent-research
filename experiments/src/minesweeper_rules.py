"""Reproduce the 100-board offline rule baseline from the repository root."""

import asyncio
import contextlib
import io
import json
from collections import Counter

from game_agent_harness.tools import Tools

from games.minesweeper.src.minesweeper import CENTER, Board, neighbors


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
        args = {
            "kind": "click",
            "x": (target % 9 + 0.5) / 9,
            "y": (target // 9 + 0.5) / 9,
        }
        call = {
            "id": str(len(clicks)),
            "name": "actions",
            "arguments": json.dumps(args),
        }
        result = await tools.dispatch(call, lambda: True)
        assert json.loads(result)["status"] == "executed" and clicks[-1] == target
    return board.status, len(clicks)


async def main():
    with contextlib.redirect_stdout(io.StringIO()):
        runs = [await play(seed) for seed in range(100)]
    print(Counter(status for status, _ in runs), sum(n for _, n in runs))


if __name__ == "__main__":
    asyncio.run(main())
