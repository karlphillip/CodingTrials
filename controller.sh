#!/bin/sh
# Companion to controller.cmd. Preserve argument boundaries and propagate the exit code.
set -eu
CDPATH='' cd -P "$(dirname "$0")"
exec "${CODINGTRIALS_PYTHON:-python3}" -B -m controller "$@"
