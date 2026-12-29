#!/bin/sh
# Companion to codingtrials.cmd. The controller resolves paths from the checkout.
set -eu
CDPATH='' cd -P "$(dirname "$0")"
exec "${CODINGTRIALS_PYTHON:-python3}" -B codingtrials.py "$@"
