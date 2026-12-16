"""Load the bundled system prompt or a user-supplied UTF-8 file."""

from pathlib import Path

DEFAULT_PROMPT = Path(__file__).parent.parent / "system.txt"


def load_prompt(path: Path | None = None) -> str:
    return (path or DEFAULT_PROMPT).read_text(encoding="utf-8")
