#!/usr/bin/env bash
# Phase 3B — official System B baseline (real model required).
set -euo pipefail

REPO="${REPO:-/Users/jeet/github/agentic_chess_coach}"
COACH_ROOT="${COACH_ROOT:-/tmp/think64-ui/services/coach}"
CHESS_API_URL="${CHESS_API_URL:-http://127.0.0.1:8064}"
STOCKFISH_PATH="${STOCKFISH_PATH:-$REPO/services/chess-engine/third_party/stockfish/stockfish-macos-m1-apple-silicon}"
PY="${PY:-$REPO/services/chess-engine/.venv/bin/python}"
COACH_PY="${COACH_PY:-/tmp/think64-ui/.venv/bin/python}"

if [[ -z "${OPENAI_API_KEY:-}" ]]; then
  echo "Set OPENAI_API_KEY first (real model). Scripted LLM is not System B." >&2
  exit 2
fi

export OPENAI_API_KEY
export COACH_LLM=openai
export COACH_MODEL_FAST="${COACH_MODEL_FAST:-~openai/gpt-luna-latest}"
export COACH_MODEL_DEEP="${COACH_MODEL_DEEP:-~openai/gpt-luna-latest}"
export COACH_EFFORT_FAST="${COACH_EFFORT_FAST:-low}"
export COACH_EFFORT_DEEP="${COACH_EFFORT_DEEP:-high}"
# Optional OpenAI-compatible gateway (OpenCode, etc.). Leave unset for api.openai.com.
# export OPENAI_BASE_URL=https://opencode.ai/inference/openai/v1
export CHESS_API_URL
export COACH_ROOT
export STOCKFISH_PATH

# Ensure coach deps
if [[ ! -x "$COACH_PY" ]]; then
  python3 -m venv /tmp/think64-ui/.venv
  COACH_PY=/tmp/think64-ui/.venv/bin/python
  "$COACH_PY" -m pip install -q -r /tmp/think64-ui/services/coach/requirements.txt
fi

# Chess service health (start separately if needed)
if ! curl -sf "$CHESS_API_URL/v1/health" >/dev/null; then
  echo "Chess service not healthy at $CHESS_API_URL" >&2
  echo "Start with:" >&2
  echo "  export STOCKFISH_PATH=$STOCKFISH_PATH" >&2
  echo "  cd $REPO/services/chess-engine && .venv/bin/python -m chess_service" >&2
  exit 2
fi

echo "=== N=150k operational probe (does not change coach) ==="
"$PY" "$REPO/eval/baseline/ops_n150k_probe.py" --chess-url "$CHESS_API_URL"

echo "=== System B DEV (83) ==="
"$COACH_PY" "$REPO/eval/baseline/run_official_b.py" --split dev --chess-url "$CHESS_API_URL" --coach-root "$COACH_ROOT"
"$PY" "$REPO/eval/baseline/score_official_b.py" --split dev

echo "=== System B TEST (35) — freeze only; do not use for Phase 4 design ==="
"$COACH_PY" "$REPO/eval/baseline/run_official_b.py" --split test --chess-url "$CHESS_API_URL" --coach-root "$COACH_ROOT"
"$PY" "$REPO/eval/baseline/score_official_b.py" --split test

echo "Done. Raw traces: $REPO/eval/baseline/system_b/raw/{dev,test}/"
echo "Next: human-annotate DEV S2/S3 using eval/baseline/system_b/annotations/ templates,"
echo "then fill failure taxonomy in eval/reports/phase3b_baseline.md"
