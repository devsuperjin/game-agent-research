# Cradle

[Research index](../README.md#architecture-research) · [Original RDR2 architecture](https://arxiv.org/html/2403.03186v1) · [Multi-game implementation](https://github.com/BAAI-Agents/Cradle)

Cradle makes the result of the previous action an input to the next plan. This is particularly useful when a valid key press has no visible effect.

## Architecture

![The agent gathers evidence, reflects on outcomes, selects a task, retrieves skills and plans input. Memory connects these steps.](diagrams/cradle.svg)

The original case study divides the loop into six cooperating modules. Information gathering extracts relevant evidence from the screen. Self-reflection compares the outcome with the last plan. Task inference decides what to attempt next. Skill curation retrieves, revises or creates reusable procedures. Action planning selects and parameterizes those procedures. Memory supports the other modules across iterations.

For example, if a menu stays open after a selection, a controller can compare successive screenshots, reconsider which screen is active and choose a different interaction. The repository also includes per-game configurations, resources and composite skills. The original RDR2 study and later multi-game code cover different scopes.

## Difference from our harness

Our [executor](../game-agent-harness/src/game_agent_harness/core/desktop/__init__.py) reports whether an input was simulated or dispatched. A dispatched click may miss a button. Our [prompt](../game-agent-harness/src/game_agent_harness/system.txt) asks the model to wait for visual evidence, but there is no independent outcome check. Our action schema also deliberately limits what the model can execute. Cradle uses executable skills and more explicit planning stages.

The useful first comparison is the outcome check. Adding a complete skill library would also change the action space, and extra model calls could increase observation age.

## Proposed experiment

In a controlled menu task, deliberately ignore a known fraction of clicks. Keep that schedule hidden from both agents. Compare the baseline with a variant that asks the same model to check the visible menu state before retrying. Measure false success reports, redundant clicks, recovery time and added latency. Keep the existing action allowlist and the same observation budget.
