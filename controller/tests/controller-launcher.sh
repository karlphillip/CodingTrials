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
"$root/controller.sh" list --profile challenge-5-pilot --json | python3 -c '
import json, sys
data = json.load(sys.stdin)
assert data["projects"] == data["trials"] == 8 and data["repeats"] == 1
assert all(t["contract"]["version"] == 1 for t in data["tasks"])
'
"$root/controller.sh" audit | python3 -c '
import json, sys
data = json.load(sys.stdin)
assert not data["ranked"] and data["projects"] == 16 and data["cases"] == 32
'
"$root/controller.sh" list --profile challenge-8-pilot --json | python3 -c '
import collections, json, sys
data = json.load(sys.stdin)
assert data["projects"] == data["trials"] == 8 and data["repeats"] == 1
assert collections.Counter(t["domain"] for t in data["tasks"]) == {"Python":2, "C++":2, "Vision":2, "Graphics":2}
'
"$root/controller.sh" list --profile challenge-8 --json | python3 -c '
import collections, json, sys
data = json.load(sys.stdin)
assert data["projects"] == data["trials"] == 32 and data["repeats"] == 1
assert collections.Counter(t["domain"] for t in data["tasks"]) == {"Python":8, "C++":8, "Vision":8, "Graphics":8}
'
"$root/controller.sh" list --profile challenge-9-pilot --json | python3 -c '
import collections, json, sys
data = json.load(sys.stdin)
assert data["projects"] == data["trials"] == 16 and data["repeats"] == 1
assert collections.Counter(t["domain"] for t in data["tasks"]) == {"Python":4, "C++":4, "Vision":4, "Graphics":4}
'
"$root/controller.sh" list --profile challenge-9-pilot-r2 --json | python3 -c '
import collections, json, sys
data = json.load(sys.stdin)
assert data["projects"] == data["trials"] == 16 and data["repeats"] == 1
assert collections.Counter(t["domain"] for t in data["tasks"]) == {"Python":4, "C++":4, "Vision":4, "Graphics":4}
'
