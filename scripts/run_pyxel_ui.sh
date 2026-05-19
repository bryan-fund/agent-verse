#!/usr/bin/env bash
set -euo pipefail

cd /Users/jaden/Documents/agentverse

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi

source .venv/bin/activate
python -m pip install -r requirements.txt >/dev/null
python pyxel_ui/app.py
