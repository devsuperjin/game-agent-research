# Minesweeper · Strata on native Wayland

**2026-12-16** · [Rule-based baseline](2026-12-16-minesweeper-rules.md)

Can a local model play a complete board through the harness's native Wayland
capture and input path? This run uses the PySide6 Minesweeper game at seed 0,
a 9 × 9 board with 10 mines and a safe center opening. The GNOME 46 Wayland
session runs at 3840 × 2160 with scale 2.0; the harness captures the game board's
720 × 720 physical-pixel rectangle at `(165, 237)` through Mutter's ScreenCast
and RemoteDesktop D-Bus APIs and sends pointer clicks through the same session.
The model is the local Strata endpoint `qwen3.8-flash-next-q2_0` through the
Chat Completions provider. The runner gives one normalized click per turn, a
1200 s decision timeout, a 1500 s observation TTL and a 25-turn budget.

## Results

| Boards | Won | Lost | Stalled | Turns | Wall time |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 0 | 0 | 13 | 792 s |

The model revealed all 71 safe cells without hitting a mine. It identified all
10 mines by turn 6 and deduced the remaining safe cells from adjacent numbers.
Eleven clicks changed the board; two clicks targeted cells that were already
revealed (turns 8 and 12), leaving the board unchanged until the next turn.
Decision latency ranged from 5.4 s to 143.5 s (median 54.5 s), mostly spent in
local model inference. Every tool call returned `executed`.

Two earlier attempts were stopped before producing a score. The first driver
waited for the wrong session-cache filename; the second exposed a one-turn
capture lag because `videorate` dropped click-repaint frames. The runner and
capture pipeline were fixed before the recorded run.

## Reproduce

Requires GNOME/Mutter, `gst-launch-1.0` and a Wayland session. Start the game
and keep its window focused:

```sh
cd games/minesweeper
uv run --locked python src/minesweeper.py 0
```

From the repository root, run the [Wayland E2E runner](src/wayland_minesweeper.py):

```sh
uv run --project game-agent-harness --locked python -m experiments.src.wayland_minesweeper \
  --base-url http://127.0.0.1:8080/v1 --model qwen3.8-flash-next-q2_0 \
  --region 165 237 720 720
```

The region is in Mutter screen-cast pixels for this display scale and window
position. Adjust it for other layouts. The runner writes harness output to the
ignored `.runtime/` directory.

## Limitations

Only one seed and one model run were evaluated. Native Wayland does not offer a
foreground-window check to this harness, so focus must be maintained manually.
The run measures end-to-end play on one fixed layout, not perception accuracy,
generalization or cost against the rule baseline. The two no-op clicks show
that the model can misread already-revealed cells from the screenshot.

## Decision

Keep the native Wayland capture/input path as the Linux desktop experiment
track. Next, reserve fresh seeds, compare against the rule-based baseline on the
same layouts, and record latency and invalid-click rates separately.
