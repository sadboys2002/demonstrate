#!/bin/zsh
# Builds whatever is missing and launches Demonstrate.
set -e
ROOT="${0:A:h}"
[[ -f "$ROOT/bridge/build/run.classpath" ]] || "$ROOT/bridge/build.sh"
cd "$ROOT/app"
swift build -c release
DEMONSTRATE_ROOT="$ROOT" exec .build/release/Demonstrate
