#!/bin/zsh
# Starts the AI lab: builds the bridge if needed, then serves the dashboard on http://127.0.0.1:8765
# usage: lab/lab.sh [--port N] [--workers N] [--heap MB]
set -e
ROOT="${0:A:h:h}"
[[ -f "$ROOT/bridge/build/run.classpath" && -f "$ROOT/bridge/build/classes/demonstrate/bridge/SimWorker.class" ]] || "$ROOT/bridge/build.sh"
exec python3 "$ROOT/lab/server.py" "$@"
