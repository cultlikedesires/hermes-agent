# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Hermes Agent (Nous Research) is a self-improving AI agent: a CLI (`hermes`), an
Ink/React TUI, a multi-platform messaging gateway (Telegram, Discord, Slack,
WhatsApp, Signal, etc.), a plugin/skills system, and a cron scheduler, all
built around one core `AIAgent` conversation loop that can run on local,
Docker, SSH, Modal, Daytona, or Singularity backends.

**`AGENTS.md` in this repo is the canonical, exhaustive developer guide** —
plugin authoring, skill authoring standards, the skin/theme system, memory
providers, config loaders, profiles, delegation, cron, kanban, and a long
list of known pitfalls. Read it before any non-trivial change; this file only
covers what you need to get oriented and start working.

## Coding Discipline (Karpathy Principles)

These behavioral guardrails apply to every task in this repo.

1. **Think before coding.** State assumptions, surface tradeoffs, present
   multiple interpretations instead of silently picking one. If something is
   unclear, stop and ask.
2. **Simplicity first.** Minimum code that solves the problem — no speculative
   abstractions, configurability, or error handling for impossible cases.
3. **Surgical changes.** Touch only what the task requires. Match existing
   style, don't refactor what isn't broken, only clean up orphans your own
   changes created.
4. **Goal-driven execution.** Turn vague tasks into verifiable success criteria
   (write the failing test first, then make it pass) and loop until verified.

## Commands

```bash
# Setup (prefer .venv; scripts/run_tests.sh also falls back to venv, then
# $HOME/.hermes/hermes-agent/venv for worktrees sharing a venv)
uv venv .venv --python 3.11
source .venv/bin/activate
uv pip install -e ".[all,dev]"

./hermes              # run the CLI (auto-detects the venv)
hermes --tui           # Ink/React TUI instead of the classic prompt_toolkit CLI
hermes gateway         # start the messaging gateway
```

**Tests** — always use the wrapper, never call `pytest` directly (it enforces
`TZ=UTC`, `LANG=C.UTF-8`, `PYTHONHASHSEED=0`, blanked credential env vars, and
per-file subprocess isolation to match CI):

```bash
scripts/run_tests.sh                                  # full suite
scripts/run_tests.sh tests/gateway/                   # one directory
scripts/run_tests.sh tests/agent/test_foo.py::test_x  # one test
scripts/run_tests.sh -v --tb=long                     # pass-through pytest flags
scripts/run_tests.sh --no-isolate tests/foo/           # disable subprocess isolation for faster debugging
```

Don't write change-detector tests (asserting exact model catalogs, config
version literals, or enumeration counts) — assert behavior/invariants instead
(e.g. "every catalog entry has a context-length entry"). See "Testing" in
AGENTS.md for the full rationale and examples.

**Lint / typecheck:**

```bash
ruff check .    # blocking in CI (see [tool.ruff.lint] in pyproject.toml)
ty check        # type checker (ty, not mypy)
```

**TUI (`ui-tui/`):**

```bash
cd ui-tui
npm install
npm run dev         # watch mode
npm run type-check  # tsc --noEmit
npm run lint        # eslint
npm run fmt         # prettier
npm test             # vitest
```

**Docs site (`website/`):** `npm run build` (Docusaurus), `npm run typecheck`.

## Architecture

### File dependency chain

```
tools/registry.py  (no deps — imported by all tool files)
       ↑
tools/*.py  (each calls registry.register() at import time)
       ↑
model_tools.py  (imports tools/registry + triggers tool discovery)
       ↑
run_agent.py, cli.py, batch_runner.py, environments/
```

Auto-discovery: any `tools/*.py` file with a top-level `registry.register()`
call is imported automatically. But registering a tool doesn't expose it to
an agent — it must also be added to a toolset in `toolsets.py`
(`_HERMES_CORE_TOOLS` is the default bundle every platform inherits from).

### Core loop (`run_agent.py` — `AIAgent`)

`AIAgent.run_conversation()` is a synchronous loop: call the model with the
current messages + tool schemas; if the response contains tool calls, run
each through `model_tools.handle_function_call()` and append results as
`tool` messages; repeat until a plain-content response or
`max_iterations`/budget is exhausted. Messages follow OpenAI chat format;
reasoning content lives in `assistant_msg["reasoning"]`.

### Three UIs share the same agent

- **CLI (`cli.py`, `HermesCLI`)** — Rich + prompt_toolkit. Slash commands are
  defined once in a central `COMMAND_REGISTRY` (`hermes_cli/commands.py`) and
  every consumer (CLI dispatch, gateway dispatch/help, Telegram command menu,
  Slack subcommands, autocomplete) derives from it — add a `CommandDef` there
  plus a handler in `HermesCLI.process_command()`, nothing else.
- **TUI (`ui-tui/` + `tui_gateway/`)** — Ink (Node/TypeScript) talks
  newline-delimited JSON-RPC over stdio to a Python gateway
  (`tui_gateway/server.py`). TypeScript owns the screen; Python owns
  sessions/tools/model calls/slash-command logic. The web dashboard
  (`hermes dashboard`) embeds the *real* `hermes --tui` over a PTY bridge —
  never rebuild the transcript/composer in React; extend Ink instead.
- **Gateway (`gateway/`)** — one process serving many messaging platforms via
  per-platform adapters in `gateway/platforms/`.

### Plugins vs. core tools

Prefer plugins over touching core. A plugin lives in `~/.hermes/plugins/<name>/`
(or `plugins/<name>/` in-tree for bundled ones), exposes `register(ctx)`, and
can register tools, lifecycle hooks (`pre_tool_call`, `post_tool_call`,
`pre_llm_call`, `post_llm_call`, `on_session_start`, `on_session_end`), or CLI
subcommands. Separate discovery systems exist for memory providers
(`plugins/memory/<name>/`, `MemoryProvider` ABC) and model providers
(`plugins/model-providers/<name>/`, `providers.register_provider(...)`).
Plugins must never modify core files (`run_agent.py`, `cli.py`,
`gateway/run.py`, `hermes_cli/main.py`) — if a plugin needs a new capability,
extend the generic hook/ctx surface instead.

**Policy:** no new in-tree memory providers — new memory backends ship as
standalone plugin repos, not under `plugins/memory/`.

### Skills vs. tools vs. optional-skills

`skills/` are built-in and loadable by default; `optional-skills/` are
heavier/niche skills shipped in-repo but installed on demand via
`hermes skills install`. Skill descriptions in `SKILL.md` frontmatter must be
≤ 60 characters and reference native Hermes tools/MCP servers by name, not
raw shell utilities the agent already wraps (`grep`→`search_files`,
`cat`/`head`/`tail`→`read_file`, `sed`/`awk`→`patch`).

### Config

Three separate config loaders exist — `load_cli_config()` (CLI, `cli.py`),
`load_config()` (`hermes tools`/`hermes setup`, `hermes_cli/config.py`), and a
raw YAML load in the gateway (`gateway/run.py`/`gateway/config.py`). If a new
config key works in one surface but not another, you're missing it in one of
these. Secrets (API keys/tokens) go in `.env` via `OPTIONAL_ENV_VARS`;
everything else (timeouts, flags, paths) goes in `config.yaml` via
`DEFAULT_CONFIG`.

### Dependency pinning (supply-chain policy)

All dependencies need upper bounds: PyPI packages `>=floor,<next_major`
(tighter for pre-1.0), git deps pinned to a commit SHA, GitHub Actions pinned
to a SHA with a version comment. Never commit a bare `>=X.Y.Z`. Run `uv lock`
after editing `pyproject.toml`.

## TypeScript Style

Applies across `ui-tui/`, `apps/desktop`, `web/`, `website/`.

- Prefer small nanostores over component state for anything shared or read by
  distant UI; each feature owns its atoms, persistence lives beside the atom.
- Components that render from an atom use `useStore`; non-rendering actions
  read with `$atom.get()`.
- No monolithic hooks — a hook owns one narrow job; prefer colocated action
  modules over hidden god hooks.
- Prefer interfaces for public props; extend React primitives
  (`React.ComponentProps<'button'>`, `Omit<...>`, `Pick<...>`) rather than
  redeclaring shapes.
- Pure-side-effect callbacks use the terse void form: `onClick={() => void save()}`.
- Table-driven beats condition ladders for mapping ids/routes/views.
- `src/app` owns routes/pages, `src/store` owns shared atoms, `src/lib` owns
  shared pure helpers.

## Known Pitfalls (see AGENTS.md for the full list)

- Never hardcode `~/.hermes` — use `get_hermes_home()` / `display_hermes_home()`
  so multi-profile installs stay isolated.
- Tests must not write to the real `~/.hermes/`; the isolation plugin and
  `conftest.py` already sandbox `HOME` per test.
- Squash-merging a stale branch can silently revert recent fixes — check
  what's actually landing, not just that CI is green.
