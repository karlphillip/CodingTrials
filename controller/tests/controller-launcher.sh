#!/bin/sh
# No Docker or network required. Verify real parsing, scoped counts and error propagation.
set -eu
root=$(CDPATH='' cd -P "$(dirname "$0")/../.." && pwd)
cd "${TMPDIR:-/tmp}"
listing=$("$root/controller.sh" list --profile complete --domain '3D graphics' --difficulty Expert --json)
printf '%s\n' "$listing" | python3 -c '
import json, sys
data = json.load(sys.stdin)
assert data["domain"] == "graphics" and data["difficulty"] == "expert"
assert data["projects"] == 6 and data["trials"] == 18
'
result=0
"$root/controller.sh" list --domain invalid > /dev/null 2>&1 || result=$?
[ "$result" = 2 ]
"$root/controller.sh" list --profile challenge-4 --json | python3 -c '
import json, sys
data = json.load(sys.stdin)
assert data["projects"] == data["trials"] == 24 and data["repeats"] == 1
'
