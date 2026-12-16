# Game Agent Research

Can agents learn to work together in games and carry those skills into unfamiliar environments?

```mermaid
flowchart LR
    A[Single-player agent] --> B[Multi-agent cooperation] --> C[Real-time FPS] --> D[Real-world transfer]
```

## Current focus

**How well can one agent choose its next action in a single-player game?**

First, [choose a reproducible game task](https://github.com/devsuperjin/game-agent-research/issues/1). Then [compare the agent’s decisions with a simple rule-based strategy](https://github.com/devsuperjin/game-agent-research/issues/7). Both receive the same observations and use the same controls so we can isolate the effect of their choices. The [Python harness](game-agent-harness/) supports simulated actions for this comparison.

[Research backlog](https://github.com/devsuperjin/game-agent-research/issues) · [Milestones](https://github.com/devsuperjin/game-agent-research/milestones) · [Propose an experiment](https://github.com/devsuperjin/game-agent-research/issues/new/choose)

## Games and experiments

All Python projects use [uv](https://docs.astral.sh/uv/) with a local
`pyproject.toml`, `.python-version` and `uv.lock`. Run commands from the
corresponding project directory.

- [Game Agent Harness](game-agent-harness/) runs the agent.
- [Minesweeper](games/minesweeper/src/minesweeper.py) is a standalone PySide6 game.
- [Experiment log](experiments/) tracks our test results and reproduction steps.

### Play Minesweeper

From the repository root, run the following commands on a desktop with PySide6 support.

```sh
cd games/minesweeper
uv run --locked python src/minesweeper.py 0
```

Change the optional seed to replay another layout. The center and its neighbors
are always safe. Click the green plus to start. Left-click to reveal a cell and
right-click or Control-click to flag it. **Retry** repeats the layout and
**Next board** advances the seed. Reveal all 71 safe cells to win.

## Architecture research

These notes compare five published systems with our [current harness](game-agent-harness/README.md#architecture). The comparisons are based on published evidence. The proposed experiments have not been run.

| System | Question for our single-player agent |
| --- | --- |
| [Lumine 2](research/lumine-2.md) | How can five observations per second support 30 keyboard updates? |
| [SIMA 2](research/sima-2.md) | How can one model choose when to speak and when to act? |
| [NitroGen](research/nitrogen.md) | What can a visual controller do without a language goal? |
| [Cradle](research/cradle.md) | How can the agent tell whether an input changed the game? |
| [GamingAgent](research/gaming-agent.md) | How can we isolate the effect of the harness on decisions? |

## Roadmap

Each stage has a question that could change the direction of the project. The first stage has an offline rule-based baseline. Model evaluation is pending.

| Stage | Experiment | Evidence for moving forward |
| --- | --- | --- |
| [1 · Single-player](https://github.com/devsuperjin/game-agent-research/milestone/1) | Give a multimodal agent video frames and a task. Let it plan, act and learn from feedback. | It beats a scripted baseline on unseen layouts within a fixed time and cost budget. |
| [2 · Multiplayer](https://github.com/devsuperjin/game-agent-research/milestone/2) | Give teammates different information in a cooperative game. Compare independent play, messaging and coaching from consenting expert players. | Communication improves completion on new puzzles under the same compute budget. |
| [3 · Real-time FPS](https://github.com/devsuperjin/game-agent-research/milestone/3) | Test a cooperative checkpoint course in a private first-person game environment under varying delays. | The team retains its advantage within a response-time budget set before testing. |
| [4 · Real-world transfer](https://github.com/devsuperjin/game-agent-research/milestone/4) | Evaluate a learned coordination policy in a logistics simulator with a human reviewing proposed schedules. | It improves on a scheduling baseline without increasing constraint violations. A separate review determines whether a field trial is justified. |

The long-term research question includes high-stakes settings such as defense. The initial transfer study is limited to civilian simulation. Game performance alone cannot establish real-world readiness.

## What could become a product?

| Potential customer | Offer to test | Evidence to seek |
| --- | --- | --- |
| Game studios | Automated regression runs priced per completed scenario | A studio supplies a recurring test and agrees to a paid pilot. |
| Players | Subscription for a practice partner in supported games | Players return for repeat sessions and choose to pay. |
| Studios and esports teams | Licensed teamwork SDK or training simulator | A partner integrates it into an existing training workflow and measures improvement. |
| Public agencies and system integrators | Human-reviewed simulation and integration services | A partner defines acceptance criteria and a procurement path. |

## How to run the research

1. Pick a milestone and open one issue per question. Check the backlog for duplicates first.
2. Before running anything, record the baseline, held-out cases, budget and decision threshold. Use only authorized environments and data.
3. Keep progress in the issue. Save reproducible findings in a pull request under `experiments/`, including negative results. Link the issue with `Closes #N`.
4. Close a milestone after summarizing what the evidence supports and whether to advance, repeat or stop. The completion percentage measures closed work, not scientific confidence.

The README holds the research direction. Issues own work status. Reports preserve evidence.
