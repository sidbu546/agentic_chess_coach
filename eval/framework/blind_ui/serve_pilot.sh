#!/usr/bin/env bash
# Serve DEV pilot UI with Chessground assets. Requires chess service on :8064 for Stockfish.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PY="$ROOT/services/chess-engine/.venv/bin/python"
if [[ ! -x "$PY" ]]; then PY=python3; fi
"$PY" "$ROOT/eval/framework/pilot/run_dev_pilot.py"
cd "$ROOT/eval/framework/pilot/results"
echo "UI:  http://127.0.0.1:8766/rater.html?data=pilot_packet.json&rater=YOURNAME"
echo "API: http://127.0.0.1:8064  (Stockfish 17.1 — required for live analysis)"
exec python3 -m http.server 8766
