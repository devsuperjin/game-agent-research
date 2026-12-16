# NitroGen

[Research index](../README.md#architecture-research) · [Technical report, section 4 and appendix](https://arxiv.org/html/2601.02427v1) · [Project, data and weights](https://nitrogen.minedojo.org/)

NitroGen studies how much control a model can learn when the visible scene already suggests the task. That assumption matters when comparing it with an instruction-following agent.

## Architecture

![Training uses footage paired with gamepad inputs. At inference one frame conditions a transformer that predicts 16 controller steps.](diagrams/nitrogen.svg)

Training pairs gameplay footage with controller inputs recovered from visible gamepad overlays. The project reports about 40,000 hours from over 1,000 games. This is training coverage, not a count of games completed.

A 256 × 256 RGB frame passes through SigLIP 2. A diffusion transformer attends to the visual features and generates 16 future gamepad actions using flow matching. The published policy uses one context frame and removes the language and state encoders from its GR00T-derived design. Sixteen predicted steps describe a sequence length, not a measured frequency.

## Difference from our harness

Our [inference adapters](../game-agent-harness/src/game_agent_harness/inference.py) accept a language goal and return explicit tool calls. Our [action schema](../game-agent-harness/src/game_agent_harness/tools/actions.py) models individual keyboard and pointer events. NitroGen directly predicts controller states, including continuous values. Translating its output into individual key taps would discard timing and analog information.

A gamepad adapter would solve only the execution part. If the same screen allows either collecting an item or leaving the room, the published policy lacks an input for selecting between those goals. Connecting a planner would require a tested conditioning or policy-selection mechanism.

## Proposed experiment

Compare a visually unambiguous movement task with a second task that uses the same starting image and two possible instructions. Measure path completion, correct destination and unnecessary direction changes separately. This distinguishes smooth movement from following the player's goal.
