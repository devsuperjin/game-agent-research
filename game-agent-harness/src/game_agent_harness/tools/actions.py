"""Keyboard and mouse input for a single observation."""

import inspect
from typing import Literal

from pydantic import Field

from . import Arguments, tool


class Action(Arguments):
    kind: Literal["tap", "move", "click"]
    key: Literal["w", "a", "s", "d", "up", "down", "left", "right", "space"] | None = (
        None
    )
    x: float | None = Field(None, ge=0, le=1)
    y: float | None = Field(None, ge=0, le=1)

    def model_post_init(self, context):
        if self.kind == "tap":
            if not self.key or self.x is not None or self.y is not None:
                raise ValueError("Tap needs only a key")
        elif self.key is not None or self.x is None or self.y is None:
            raise ValueError("Mouse needs only x and y")


@tool(Action, action=True)
async def actions(data: Action, *, execute):
    """Tap a key or move/left-click using normalized x,y from top left."""
    if execute is None:
        return {"status": "simulated"}
    result = execute(data)
    if inspect.isawaitable(result):
        await result
    return {"status": "executed"}
