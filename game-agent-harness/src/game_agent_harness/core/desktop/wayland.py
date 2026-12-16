"""Bind input actions to a shared native Wayland session."""

KEYSYMS = {
    "w": 0x77,
    "a": 0x61,
    "s": 0x73,
    "d": 0x64,
    "space": 0x20,
    "up": 0xFF52,
    "down": 0xFF54,
    "left": 0xFF51,
    "right": 0xFF53,
}


def desktop(app, region, session):
    """The app label is unused because Wayland exposes no foreground check."""
    _, _, width, height = region

    async def execute(action):
        if action.kind == "tap":
            await session.tap(KEYSYMS[action.key])
            return
        await session.pointer(
            round(action.x * (width - 1)),
            round(action.y * (height - 1)),
        )
        if action.kind == "click":
            await session.click()

    return execute
