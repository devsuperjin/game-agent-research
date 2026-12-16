"""Bind local keyboard and pointer input to a foreground X11 game window."""


def desktop(app, region):
    from pynput import keyboard, mouse
    from Xlib import X, Xatom, display

    kb, pointer = keyboard.Controller(), mouse.Controller()
    left, top, width, height = region

    def foreground():
        conn = display.Display()
        try:
            root = conn.screen().root
            active = root.get_full_property(
                conn.intern_atom("_NET_ACTIVE_WINDOW"), X.AnyPropertyType
            )
            if not active or not active.value[0]:
                return set()
            window = conn.create_resource_object("window", active.value[0])
            names = set()
            title = window.get_full_property(
                conn.intern_atom("_NET_WM_NAME"), conn.intern_atom("UTF8_STRING")
            ) or window.get_full_property(Xatom.WM_NAME, X.AnyPropertyType)
            if title:
                names.add(title.value.decode("utf-8", "replace"))
            classes = window.get_full_property(Xatom.WM_CLASS, X.AnyPropertyType)
            if classes:
                names.update(
                    part.decode("utf-8", "replace")
                    for part in classes.value.split(b"\0")
                    if part
                )
            return names
        finally:
            conn.close()

    def execute(action):
        if app not in foreground():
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
