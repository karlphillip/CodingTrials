#!/usr/bin/env bash
# Backward-compatible entry point for the v2 preflight.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -B codingtrials.py setup
