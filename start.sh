#!/usr/bin/env bash
# Linux/Mac: ./start.sh
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
python check_env.py || exit 1
python main.py
