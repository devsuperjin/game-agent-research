# GamingAgent and LMGame-Bench

[Research index](../README.md#architecture-research) · [Evaluation paper](https://arxiv.org/html/2505.15146v1) · [GamingAgent repository](https://github.com/lmgame-org/GamingAgent)

GamingAgent provides a way to measure what a harness contributes while keeping the underlying model fixed. This directly informs our [first decision experiment](https://github.com/devsuperjin/game-agent-research/issues/7).

## Architecture

![A benchmark runner compares the same model with and without perception and memory support. The evaluator records transitions and rewards.](diagrams/gaming-agent.svg)

The benchmark wraps games behind a Gym-style interaction interface. A runner obtains observations, requests a decision, applies the chosen action and records the new state and reward. The repository exposes baseline and assisted evaluation through the harness mode flag.

The paper varies perceptual support and memory. Perceptual support can turn spatial evidence into a representation the model can use more reliably. Transient memory retains recent transitions. Reflection extracts lessons from earlier attempts. The authors report different effects across games, including benefits from perception in Sokoban and memory in 2048. Some results use few runs, so the reported improvements should be tested again on our task.

## Difference from our harness

Our [desktop loop](../game-agent-harness/src/game_agent_harness/core/loop.py) observes a running game on a clock. The game can change while the model is deciding. We log tool results and observation age, but lack a standard reset, independent reward signal and reproducible episode runner. A simulator can wait for a decision and expose outcomes to the evaluator. Those conditions change what the score means.

## Proposed experiment

Start with a single-player grid puzzle and a fixed set of held-out layouts. Run each condition on the same layouts and start states.

| Condition | Input to the policy | Question |
| --- | --- | --- |
| A | Current frame and goal | How well does the model choose from vision alone? |
| B | A plus recent observations and action results | Does context reduce repeated mistakes? |
| C | A plus a spatial description derived from the same frame | Is perception limiting the score? |
| D | Both additions | Do they help together? |

Use a resettable backend to isolate history. Keep the model version, available moves, prompt outside the tested addition and action budget fixed. Keep simulator state and rewards in the evaluator unless all conditions receive them. Compare against a simple rule-based player on equivalent observations. Report paired success counts, invalid moves, repeated states, p95 observation age and cost per success. Count timeouts as failures and report human interventions separately.

This is a proposed protocol. The repository currently contains no measured scores for these conditions.
