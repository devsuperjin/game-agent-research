"""Session-local Sliding-And-Sawtooth Hybrid visual memory."""

import json
from collections import deque
from dataclasses import dataclass, field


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
        if not self.instant and (
            turn.commentary or len(self.recent) + 1 >= self.recent.maxlen
        ):
            # A silent model can still supply visual evidence at the window boundary.
            self.episodes.append(turn)
            self.recent.clear()
        else:
            self.recent.append(turn)

    def refresh(self):
        """Live transports already have recent inputs. Periodically recall older episodes."""
        if self.completed - self._refreshed < self.recent.maxlen:
            return ()
        self._refreshed = self.completed
        return tuple(self.episodes)
