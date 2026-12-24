#!/bin/bash
set -e
cd "$(dirname "$0")"
exec .venv/bin/python -u Neon/neon_bridge.py --port 9039 live --surface-layout Neon/surface-layout.json "$@"
