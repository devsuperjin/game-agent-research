"""Bind local keyboard and pointer input to a foreground game window."""

import sys


def desktop(app, region, wayland=None):
    if wayland is not None:
        from .wayland import desktop as bind

        return bind(app, region, wayland)
    if sys.platform == "darwin":
        from .macos import desktop as bind
    elif sys.platform.startswith("linux"):
        from .linux import desktop as bind
    else:
        raise ValueError(f"Input execution is not supported on {sys.platform}")
    return bind(app, region)
