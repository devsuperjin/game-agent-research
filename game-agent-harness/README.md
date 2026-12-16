# Game Agent Harness

## Architecture

![Game frames return to the video input after each action. A human can take over at the input control stage in the proposed design.](docs/architecture.svg)

The harness observes the game through the video stream. When input execution
is enabled, keyboard and mouse actions change the game, and the next frame
feeds back into the harness.

The model can describe the situation and its next move in ordinary language.
The terminal displays this commentary and [session memory](#visual-memory) keeps key moments. Only an explicit `actions` call can
operate the game. Neither output requires the other. Gemini Live keeps the
conversation in the active session. Restarting the session loses that context.

The dashed line shows a planned feature. During human takeover, the player
would control the keyboard and mouse while the harness continues observing
and suppresses agent actions.

## Setup

Run the commands below from the harness directory. From the repository root, run `cd game-agent-harness` first.

- [CLI](src/game_agent_harness/harness.py)
- [Decision loop and task lifecycle](src/game_agent_harness/core/loop.py)
- [Video sources](src/game_agent_harness/video/)
- [Providers and session setup](src/game_agent_harness/providers/)
- [Prompt loader](src/game_agent_harness/core/prompt.py) and [default prompt](src/game_agent_harness/system.txt)
- [Desktop input](src/game_agent_harness/core/desktop/__init__.py)
- [Tests](src/tests/)

Use Python 3.12 and [uv](https://docs.astral.sh/uv/concepts/projects/sync/).
The checked-in lockfile covers the CLI, optional desktop dependencies and dev tools.
Use `uv add` to change dependencies and review the corresponding lockfile diff.

## Run on macOS

**The default source now shares your entire primary display with the selected
model endpoint, including other windows.** Use `--region` for a game-only
rectangle or `--video none` to disable capture.

Start with a text-only dry run. Set `GEMINI_API_KEY` in your environment using
a secret manager. The harness does not load .env files.

```sh
uv sync --locked --extra desktop
uv run --locked game-harness --video none
```

Enter a goal and press Return. Use `/quit` or Ctrl-C to exit. To include a game
region and microphone, adjust the coordinates before starting:

```sh
uv run --locked --extra desktop game-harness \
  --region 100 100 960 540 --mic --tick 2
```

The four numbers are left, top, width and height in desktop coordinates.
Screen Recording and Microphone access may be required. All pixels in that
rectangle (including overlays), microphone audio, prompts and tool results go
to the selected endpoint. Use an authorized single-player sandbox and keep other
windows outside the region. Automatic ticks incur inference costs. Omit
`--tick` for manual text prompts or Gemini voice turns. The microphone captures
the default input device, not system playback.

**Mouse and keyboard actions are simulated by default.** To enable them, add
`--execute-app <game-bundle-id>` and grant Accessibility access. The harness
checks the frontmost application's bundle ID before each action. This check
does not isolate windows or prevent focus races. Keep the rectangle inside
the game. Stop the process before switching applications.

## Run on Linux

The desktop extra installs `pynput` and `python-xlib` for X11 input. The dry run
and options are the same as on macOS. `--execute-app` accepts the title or
WM_CLASS of the active X11 window:

```sh
uv sync --locked --extra desktop
uv run --locked --extra desktop game-harness \
  --video x11 --region 100 100 960 540 --execute-app Minesweeper
```

On Wayland, `--video screen` cannot read the desktop and returns black frames.
`--video x11` captures the chosen rectangle from the X11 window that covers it.
The frontmost-window check and region limits apply as on macOS.

To capture and control a native Wayland window on GNOME, use `--video wayland`
with an explicit region. It calls Mutter's RemoteDesktop and ScreenCast D-Bus
APIs directly, captures the region through PipeWire with `gst-launch-1.0`, and
sends pointer and keyboard events through the same session. The `desktop` extra
is not required for Wayland capture or input.

```sh
uv run --locked game-harness \
  --video wayland --region 100 100 960 540 --execute-app Minesweeper \
  --provider chat --base-url http://127.0.0.1:8080/v1 --model my-model
```

The `--region` coordinates use the pixels of Mutter's monitor ScreenCast stream;
on scaled displays they can differ from logical desktop coordinates. This source
requires GNOME/Mutter and `gst-launch-1.0` on PATH. Frames are produced when the
region changes, and the harness repeats the latest frame at `--fps` while the
region is unchanged. Native Wayland does not expose a foreground-window query
to this harness, so `--execute-app` enables input without checking the named
application. Keep the game focused and stop the process before switching
windows.

## Video inputs

Choose one source per session. Append the options below to `uv run --locked game-harness`.

| Source | Options |
| --- | --- |
| Primary display (default) | `--video screen` |
| Desktop rectangle | `--region 100 100 960 540` |
| X11 window rectangle (Linux) | `--video x11 --region 100 100 960 540` |
| Native Wayland rectangle (GNOME) | `--video wayland --region 100 100 960 540` |
| macOS camera via AVFoundation | `--video camera:0` |
| Recorded video at playback speed | `--video ./sample.mp4` |
| Network input | `--video rtsp://localhost:8554/game` |
| No video | `--video none` |

Camera, file and network sources require the `ffmpeg` executable on PATH
(`brew install ffmpeg` on macOS). Use trusted sources. HTTP(S), RTSP and RTMP
support depends on the installed FFmpeg build. These inputs are video-only.
Use `--mic` with the desktop extra for independent microphone input.
Only screen, x11 or wayland capture with an explicit region allows
`--execute-app`. The x11 source needs the desktop extra and reads pixels from
the X11 window covering the region. The wayland source requires GNOME/Mutter
and the `gst-launch-1.0` executable on PATH and captures the chosen screen-cast
pixel rectangle.

Use `--fps` to limit sampling (default 5, capped at 1 for Gemini Live).
Use `--tick 2` for periodic decisions. At end of video, use `/quit` to
close the session. Network streams do not reconnect automatically.
For external video the observation clock starts when a JPEG reaches the
harness, so reported age excludes upstream buffering and network latency.

To implement another source, add an async generator in [video/](src/game_agent_harness/video/)
and select it in `video_source`. Yield pairs of local monotonic timestamps
and JPEG bytes. The loop closes the generator on cancellation.

## Live loop

[Gemini Live](https://ai.google.dev/gemini-api/docs/live) is the default.
Override `gemini-4-live` with `--model` if required by your account.
One session accepts JPEG frames (capped at 1 FPS), 40 ms chunks of 16 kHz mono
PCM, and text. Separate tasks capture and send media while the SDK receives
[tool calls](https://ai.google.dev/gemini-api/docs/live-tools) and transcripts.
Model audio is not played. An automatic tick only starts a turn when idle and,
if capturing, after a new frame. New typed instructions invalidate outstanding
decisions and wait for the current turn to end. Restart after a session disconnect.

A newer frame can reach the session during generation. The client cannot tell
which frames influenced a particular tool call. It limits actions to one per
decision frame and rejects observations older than `--ttl` seconds (default 3).
The terminal logs tool arguments and results, elapsed decision time and age of
the local observation in milliseconds. For server-initiated turns the decision
clock starts on the first received event. These are client timestamps, not
measurements of model compute time. Compare p50/p95 observation age and expired
actions on the same game task before increasing the decision frequency.

## Visual memory

The [memory module](src/game_agent_harness/core/memory.py) adapts the
[Lumine 2 SASH retention policy](../research/lumine-2.md#how-memory-stays-bounded)
to completed decisions. A decision includes the input text, its JPEG when
available, public commentary, tool arguments and actual results. Raw audio
is excluded from local history. The system prompt stays outside both windows.

| Option | Default | Behavior |
| --- | --- | --- |
| `--recent-frames` | 120 | Maximum recent decision turns. Each has at most one captured frame. |
| `--episodes` | 15 | Oldest key moments leave first. |
| `--memory-mode adaptive` | Enabled | Promote a turn with nonempty commentary and clear recent history. |
| `--memory-mode instant` | Optional | Request silent actions and retain a rolling window without episodes. |

For example, if the agent walks for five turns and then reports a locked
door, only the sixth turn enters episodic memory. Its screenshot and input
result stay together. The five earlier turns leave recent memory. The next
silent turn starts a new sequence.

Commentary is an observable substitute for Lumine 2's trained reasoning
signal. At the window boundary the harness requests a factual update. If the
model stays silent, it saves the boundary turn without inventing a description.
A model that comments every turn will keep only the last 15 episodes at default
settings. Put persistent goals in the system prompt. Individual instructions
can age out of memory.

### Provider behavior

- **Chat** rebuilds each request from retained episodes, recent turns and the
  current observation. Historical tool calls stay paired with their results.
  Repeated JPEG uploads can increase latency and cost. Reduce both windows for
  servers with smaller context or image limits.
- **Gemini Live and Realtime** keep their own ongoing conversations. After
  each interval of 120 completed turns (configurable with `--recent-frames`),
  the next harness prompt refreshes the session with retained episode images
  and labeled evidence. Gemini also uses native sliding-window compression.
  A voice-only turn does not itself trigger a refresh. The client cannot
  precisely evict remote history or manipulate the provider's GPU cache.

The local windows count decisions, not incoming video frames or seconds.
Gemini records the latest frame at prompt dispatch, or the first response
event for a server-initiated turn. The active context ends with the process.

### Local session cache

Each CLI session writes one JSON file per retained decision under
`.runtime/sessions/<session-id>/` in the launch directory. The terminal prints
the path at startup. Each numbered file contains the window, input text,
commentary, tool calls and results, and an optional Base64 JPEG. The cache
excludes raw microphone audio and provider credentials. Screenshots and text
can contain sensitive data. Base64 is not encryption.

Eviction removes the corresponding JSON files. Retained files remain after
exit for inspection. New sessions start empty. Delete old session directories
when no longer needed. Git ignores `.runtime/`.

## Tools and customization

The only built-in tool is `actions`. Older prompts must remove the separate
intent call. The previous approval callback has been removed. Review any
custom execution policy before enabling real input.

- Edit [system.txt](src/game_agent_harness/system.txt) or use `--prompt path/to/prompt.txt` to supply a different UTF-8 prompt.
- `actions` takes a single tap such as `{"kind":"tap","key":"w"}` or a mouse
  move or left click such as `{"kind":"click","x":0.5,"y":0.5}`. Coordinates
  are normalized to the capture region.

### Add a tool

Create a Python module directly under [tools/](src/game_agent_harness/tools/).
For example, save the following as `tools/echo.py` and restart the harness.

```python
from . import Arguments, tool


class EchoArgs(Arguments):
    message: str


@tool(EchoArgs)
async def echo(data: EchoArgs):
    """Return a message to verify tool connectivity."""
    return {"message": data.message}
```

At startup, each session scans public Python modules in this package in
filename order. The function name becomes the tool name, the docstring
describes it, and the argument model supplies the JSON schema. All backends
receive the same declarations. Duplicate names fail startup. Imported
functions, undecorated helpers, subpackages and files starting with
`_` are skipped. Only install trusted modules because importing runs Python code.

Return a JSON object. Keep handlers short because the receiver awaits each
call. For input tools, follow [actions.py](src/game_agent_harness/tools/actions.py)
and use `@tool(MyArgs, action=True)`. The keyword-only `execute` callback
belongs to the current session and is absent from the model schema. It is
`None` during simulation. All action tools share the one-action limit.
Regular tools can still run after an action.

## Providers

The CLI selects a provider from the URL unless you set `--provider`.
An explicit choice must match the endpoint. Custom endpoints require `--model`.

| Provider | Automatic selection | Media handling |
| --- | --- | --- |
| [gemini-live](src/game_agent_harness/providers/gemini_live.py) | No base URL | Continuous JPEG and 16 kHz PCM |
| [chat](src/game_agent_harness/providers/chat.py) | HTTP or HTTPS | JPEG and WAV per decision |
| [realtime](src/game_agent_harness/providers/realtime.py) | WS or WSS | JPEG per decision and continuous 24 kHz PCM |

Use `GEMINI_API_KEY` for Gemini Live. Set `HARNESS_API_KEY` only when the
selected server expects a bearer token. Use TLS outside localhost.

```sh
uv run --locked game-harness --video none --provider chat --base-url http://127.0.0.1:8000/v1 --model my-model
uv run --locked game-harness --video none --provider realtime --base-url ws://127.0.0.1:8000/v1 --model my-model
```

Use `--timeout` to raise the HTTP response and per-decision timeout for a slow
local server (default 30 seconds).

HTTP uses Chat Completions with tools, the latest JPEG and up to four seconds
of WAV audio per observation. It replays retained visual turns without historical audio.
WebSocket uses [OpenAI Realtime events](https://developers.openai.com/api/docs/guides/realtime-conversations)
with continuous PCM and a still image per decision. Both use Return or
`--tick` to request decisions. They require a server and model supporting the
selected modalities and tool calling. [Standard vLLM realtime transcription](https://docs.vllm.ai/en/stable/serving/online_serving/speech_to_text/)
and [vLLM-Omni video streaming](https://docs.vllm.ai/projects/vllm-omni/en/latest/serving/)
use different capabilities and are not interchangeable with this WebSocket protocol.

## Offline checks

```sh
uv run --locked python -m unittest discover -s src/tests
uv run --locked ruff check .
uv run --locked ruff format --check .
```

Tests use loopback servers, synthetic media and simulated actions. They do
not verify hosted model availability, physical devices or inference latency.
