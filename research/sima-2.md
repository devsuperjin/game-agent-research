# SIMA 2

[Research index](../README.md#architecture-research) · [Technical report, sections 3.2–3.3](https://arxiv.org/html/2512.04797v1) · [DeepMind demonstrations](https://deepmind.google/blog/sima-2-an-agent-that-plays-reasons-and-learns-with-you-in-virtual-3d-worlds/)

SIMA 2 is the closest comparison for our decision to let the agent talk and act independently. A user can ask what the agent is doing without making narration a prerequisite for movement.

## Architecture

![Instructions and visual history guide a trained model. Its parser routes dialogue to the player and action sequences to the game.](diagrams/sima-2.svg)

The agent periodically samples 720p RGB frames. Recent observations, instructions and previous model outputs provide context. A fine-tuned Gemini Flash-Lite model chooses which outputs are appropriate at each step. A deterministic parser separates dialogue, internal reasoning and structured action sequences. The interface covers 96 keyboard keys, clicks and discretized relative mouse movement.

The authors mix gameplay demonstrations with general Gemini data during supervised fine-tuning to retain language and visual abilities. Their [self-improvement experiments](https://deepmind.google/blog/sima-2-an-agent-that-plays-reasons-and-learns-with-you-in-virtual-3d-worlds/) also use generated tasks and feedback to collect experience for training. Ordinary session history does not change model weights.

## Difference from our harness

| Component | SIMA 2 | Our Gemini Live path |
| --- | --- | --- |
| Policy | Trained on gameplay and general data | Hosted model with a configurable system prompt |
| Control | Parsed keyboard and relative mouse sequences | One validated action with a small key allowlist or normalized pointer position |
| Conversation | Model selects output modalities | Terminal shows a transcript. Only the actions tool executes input |
| Experience | Training pipeline plus recent history | Active session context, lost on restart |

See our [prompt](../game-agent-harness/src/game_agent_harness/system.txt) and [Live receiver](../game-agent-harness/src/game_agent_harness/providers/gemini_live.py). The shared Gemini name does not establish equivalent gameplay ability.

## Proposed experiment

Use a fixed puzzle with a visible goal. Halfway through, change the requested destination. Compare silent play against optional commentary on paired runs. Record actions toward the obsolete target, time to the first correct move and task success. Score spoken descriptions separately so a convincing explanation cannot count as a successful move.
