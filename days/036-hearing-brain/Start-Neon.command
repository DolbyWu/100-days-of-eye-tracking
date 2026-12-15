#!/bin/zsh
cd "$(dirname "$0")"
PY=../../../touchdesigner/.venv/bin/python
if [[ ! -x "$PY" ]]; then PY=python3; fi
exec "$PY" neon_bridge.py --port 9000 live --every-gaze
