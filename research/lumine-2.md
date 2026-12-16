# Lumine 2

[Research index](../README.md#architecture-research) · [Technical report](https://arxiv.org/html/2612.02332v1) · [Released implementation](https://github.com/LumineResearch/Lumine2)

Lumine 2 makes a useful distinction between how often a game is observed, how often the model is queried and how often the keyboard state can change. Its server retains the history that makes a single-frame request meaningful.

## Architecture

![The client sends frames at 5 Hz. The server retains recent and episodic history and returns a 200 ms plan with six keyboard states.](diagrams/lumine-2.svg)

### Follow one frame

1. The [client loop](https://github.com/LumineResearch/Lumine2/blob/main/client/lumine2_client/run.py) captures a frame and schedules inference separately from action execution. The next observation can be processed while a previous action is playing out.
2. The client sends a system prompt and the current JPEG to [POST /v1/chat/completions](https://github.com/LumineResearch/Lumine2/blob/main/server/docs/API.md). The server owns one session, ignores earlier submitted turns and rejects concurrent requests with HTTP 409. Changing the system prompt, resetting or exceeding the default 10-second idle timeout starts fresh.
3. A game-trained Qwen3.5-9B model emits a compact action string, optionally preceded by reasoning. The [client parser](https://github.com/LumineResearch/Lumine2/blob/main/client/lumine2_client/model/action_protocol.py) interprets the string. This endpoint would need a dedicated adapter for our harness because our HTTP path expects function calls.
4. Each 200 ms plan specifies relative mouse movement and scrolling for the interval plus six keyboard states. A held key can continue across slices. A new observation arrives at a nominal 5 Hz while keyboard state can update at 30 Hz. Only five new visual decisions per second are implied.

For example, holding forward for four slices and releasing it for two takes one model response. If the scene changes halfway through, the remaining slices still came from that earlier observation. The client also has an optional mouse takeover path that discards queued work and releases inputs.

## How it learns when to think

The [report, sections 4–5](https://arxiv.org/html/2612.02332v1) describes two stages. Continual pretraining learns control from demonstrations and links it to language. A second stage uses selectively annotated observations to teach the model when to reason and how to reuse previous decisions. The authors describe 263 hours of instruction annotations and 288 hours with manual reasoning annotations. The latter covers four games. These figures refer to different annotation tasks. The total training corpus exceeds 10,000 hours across 134 games. The [public release](https://github.com/LumineResearch/Lumine2#overview) lists 8,788 hours.

## How memory stays bounded

[Sliding-And-Sawtooth Hybrid (SASH)](https://github.com/LumineResearch/Lumine2/blob/main/server/docs/ARCHITECTURE.md) keeps two histories in the same model context.

| History | Retained content | Update rule |
| --- | --- | --- |
| Recent | Consecutive observations and actions | Accumulates up to 120 frames, at most 24 seconds at 5 Hz |
| Episodic | Selected observation, reasoning and action together | Keeps up to 15 episodes, dropping the oldest |

In adaptive mode, a reasoning step becomes an episode and clears the recent sequence after the response. The default configuration forces a reasoning step after 120 steps without one. The 24 seconds are a ceiling. An earlier reasoning step shortens the recent sequence. Instant mode uses a rolling window without reasoning episodes.

The custom single-session engine keeps model cache on the GPU, adjusts cached positions as history changes and uses multi-token prediction. This requires control over inference internals beyond what our Gemini Live client exposes.

## What the latency numbers mean

In the [paper's co-rendering experiment, section 6](https://arxiv.org/html/2612.02332v1), the game and model shared an RTX 5090-class GPU. With SASH, action turns averaged 136 ms with a 187 ms p99. A fixed 135-frame window averaged 185 ms with a 229 ms p99. The reported 99.6% deadline hit rate applies to action turns. Longer reasoning turns have different costs. The long-horizon gameplay evaluation used a dedicated H100. None of these figures measure our cloud round trip.

## Difference from our harness

Our [Gemini transport](../game-agent-harness/src/game_agent_harness/providers/gemini_live.py) streams at most one JPEG per second and uses [local SASH-style retention](../game-agent-harness/README.md#visual-memory) alongside provider-managed context. The client promotes public commentary turns and cannot rewind the remote KV cache. Our [executor](../game-agent-harness/src/game_agent_harness/core/desktop/__init__.py) permits one tap, pointer move or click per observation. A persistent socket alone cannot express six timed key states. Our commentary is a user-facing output and is never parsed as an action.

**Proposed experiment.** Replay the same simple movement task with single taps and short, interruptible key sequences in a simulator. Hold the model and observation schedule fixed. Measure overshoot, completion rate and time until control returns after interruption. Measure ordinary action turns separately from turns with commentary. Test memory changes independently so improvements can be attributed to one cause.
