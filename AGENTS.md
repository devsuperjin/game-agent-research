# Game Agent Research

## Project layout

- Keep all executable source code under `src/`, including games, libraries, tools, tests, examples and experiment runners. Never put implementation files at the repository root or directly in a project root.
- Place application code in each project's `src/` and its tests in `src/tests/`. A single-file game belongs at `games/<game>/src/<game>.py`.
- Keep shared experiment runners in `experiments/src/`. Use the relevant project's uv environment and document the exact command in the experiment record.
- Keep README files, configuration, Python version pins and lockfiles at the corresponding project root. Store session caches under ignored `.runtime/` directories.
- Write repository content in English. Keep external research notes in `research/` and our own experiment reports in `experiments/`. Link runnable code from reports.

## Python

- Manage every Python project with uv. Commit its `pyproject.toml`, `.python-version` and `uv.lock`. Use `uv add` for dependencies and `uv run --locked` for execution.
- After moving code, update imports, test discovery, documentation links and run commands. Verify affected projects with their own uv environments.
- From `game-agent-harness/`, run `uv run --locked python -m unittest discover -s src/tests` for the offline suite. Keep tests and experiment runners out of the installed harness package.
