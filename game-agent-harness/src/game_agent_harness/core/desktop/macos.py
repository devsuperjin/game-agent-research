"""Bind local keyboard and pointer input to a foreground macOS game."""


def desktop(app, region):
    from AppKit import NSWorkspace
    from pynput import keyboard, mouse

    kb, pointer = keyboard.Controller(), mouse.Controller()
    left, top, width, height = region

    def execute(action):
        if (
            NSWorkspace.sharedWorkspace().frontmostApplication().bundleIdentifier()
            != app
        ):
            raise RuntimeError("Game is not in focus")
        if action.kind == "tap":
            kb.tap(getattr(keyboard.Key, action.key, action.key))
        else:
            pointer.position = (
                left + round(action.x * (width - 1)),
                top + round(action.y * (height - 1)),
            )
            if action.kind == "click":
                pointer.click(mouse.Button.left)

    return execute
