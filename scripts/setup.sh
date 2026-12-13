#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/.."
pip install -q --break-system-packages -r requirements.txt 2>&1 | grep -v "WARNING" || true
pip install -q --break-system-packages --no-deps tinysoundfont 2>&1 | grep -v "WARNING" || true
python3 -m musicrender doctor
