#!/usr/bin/env bash
# Cloud Agent install phase for hermes-agent.
#
# Idempotent, non-interactive dependency refresh run after checkout:
#   1. Ensure uv is available (Astral installer, user-local).
#   2. uv sync --extra all --locked → hash-verified .venv from uv.lock.
#   3. Build the Ink TUI so `hermes --tui` works (best-effort; needs node).
#   4. Symlink `hermes` onto PATH for convenience.
#
# No dev servers, migrations, or tests run here — those belong to the agent's
# own workflow. Safe to run repeatedly and against a warm snapshot.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

export PATH="$HOME/.local/bin:$PATH"
# Keep uv from discovering unrelated config files under other homes (#21269).
export UV_NO_CONFIG=1

echo "→ Ensuring uv is installed"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
uv --version

echo "→ Installing Python dependencies (uv sync --extra all --locked)"
# Hash-verified install from uv.lock into .venv (probed first by
# scripts/run_tests.sh). --extra all == the curated extras bundle, NOT
# --all-extras (which would pull platform-bound backends like matrix).
uv sync --extra all --locked

echo "→ Building the Ink TUI (ui-tui)"
if command -v npm >/dev/null 2>&1; then
  ( cd ui-tui && npm install && npm run build )
else
  echo "  ! npm not found — skipping TUI build (Python dev environment is unaffected)"
fi

echo "→ Linking hermes onto PATH"
mkdir -p "$HOME/.local/bin"
ln -sf "$REPO_ROOT/.venv/bin/hermes" "$HOME/.local/bin/hermes"

echo "✓ hermes-agent install complete"
