# Minesweeper · Rule-based baseline

**2026-12-16** · [Benchmark selection](https://github.com/devsuperjin/game-agent-research/issues/1) · [Decision experiment](https://github.com/devsuperjin/game-agent-research/issues/7)

Can a simple policy play a complete board through the harness action tool?
This offline check uses Python 3.12, seeds 0–99, a 9 × 9 board with 10 hidden cells,
a safe center opening and a simulated 360 × 360 input surface. The policy reads
revealed numbers directly. It makes no API requests and has no access to hidden
positions. Its internal marks require no right-click support.

## Results

| Boards | Won | Stalled | Lost | Reveal clicks |
| ---: | ---: | ---: | ---: | ---: |
| 100 | 63 | 37 | 0 | 1,355 |

All clicks reached the requested cell. A stall means the two local rules ran
out of moves. More advanced deductions may still be possible. These are
development boards, with no held-out set or model scores. This run does not
test screen perception, physical input or inference latency.

## Reproduce

Run from the repository root. The test uses the harness environment and imports
the same board implementation as the Tkinter game.

[Rule-based runner](src/minesweeper_rules.py)

```sh
uv run --project game-agent-harness --locked python -m experiments.src.minesweeper_rules
```

## Decision

Keep this as a control for input mapping. For a model comparison, reserve fresh
seeds and give both players equivalent observations. Score recognition errors,
invalid clicks and unresolved boards separately.
