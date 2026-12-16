"""Session-local Sliding-And-Sawtooth Hybrid visual memory."""

import json
from base64 import b64encode
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4


@dataclass
class Turn:
    text: str
    image: bytes | None
    commentary: str = ""
    results: list[tuple[dict, str]] = field(default_factory=list)

    def record(self, call, output):
        self.results.append((call.copy(), output))

    def evidence(self):
        """Encode historical events as data, never as executable tool calls."""
        return json.dumps(
            {
                "past_input": self.text,
                "commentary": self.commentary,
                "events": [
                    {
                        "tool": call["name"],
                        "arguments": call["arguments"],
                        "result": output,
                    }
                    for call, output in self.results
                ],
            },
            ensure_ascii=False,
        )


class Sash:
    """Keep complete decisions together. Never retain raw microphone audio."""

    def __init__(self, recent=120, episodes=15, *, instant=False):
        if recent < 1 or episodes < 1:
            raise ValueError("Memory window sizes must be positive")
        self.recent = deque(maxlen=recent)
        self.episodes = deque(maxlen=episodes)
        self.instant = instant
        self.completed = 0
        self._refreshed = 0
        self.directory = None
        self._recent_files = deque()
        self._episode_files = deque()

    def start_cache(self):
        """Give this session a private cache below the launch directory."""
        if self.directory is not None:
            return self.directory
        directory = Path(".runtime").resolve() / "sessions" / uuid4().hex
        directory.mkdir(mode=0o700, parents=True)
        self.directory = directory
        return directory

    def _save(self, turn, episode):
        # Store only the new turn. Avoid re-encoding the entire image history.
        entry = {
            "turn": self.completed,
            "window": "episode" if episode else "recent",
            "text": turn.text,
            "commentary": turn.commentary,
            "image_jpeg_base64": b64encode(turn.image).decode("ascii")
            if turn.image is not None
            else None,
            "tools": [
                {"call": call, "output": output} for call, output in turn.results
            ],
        }
        path = self.directory / f"{self.completed:08d}.json"
        temp = path.with_suffix(".tmp")
        temp.write_text(
            json.dumps(entry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        temp.replace(path)
        if episode:
            while self._recent_files:
                self._recent_files.popleft().unlink(missing_ok=True)
        files = self._episode_files if episode else self._recent_files
        files.append(path)
        if len(files) > len(self.episodes if episode else self.recent):
            files.popleft().unlink(missing_ok=True)

    def history(self):
        yield from self.episodes
        yield from self.recent

    def prompt(self, text):
        if self.instant:
            return text + "\nAct without commentary. If no action is appropriate, wait."
        if len(self.recent) + 1 >= self.recent.maxlen:
            return (
                text
                + "\nGive a short factual update on game progress, including any unresolved goal."
            )
        return text

    def commit(self, turn):
        self.completed += 1
        turn.commentary = "" if self.instant else turn.commentary.strip()
        episode = not self.instant and (
            bool(turn.commentary) or len(self.recent) + 1 >= self.recent.maxlen
        )
        if episode:
            # A silent model can still supply visual evidence at the window boundary.
            self.episodes.append(turn)
            self.recent.clear()
        else:
            self.recent.append(turn)
        if self.directory is not None:
            self._save(turn, episode)

    def refresh(self):
        """Live transports already have recent inputs. Periodically recall older episodes."""
        if self.completed - self._refreshed < self.recent.maxlen:
            return ()
        self._refreshed = self.completed
        return tuple(self.episodes)
