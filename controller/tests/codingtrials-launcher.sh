#!/bin/sh
# Exercise the launcher from outside the checkout, including a Python path with spaces.
set -eu
root=$(CDPATH='' cd -P "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
cat > 'mock python' <<'MOCK'
#!/bin/sh
[ "$#" = 4 ] && [ "$1" = -B ] && [ "$2" = codingtrials.py ] &&
    [ "$3" = report ] && [ "$4" = 'two words' ] &&
    [ "$LEB_API_KEY" = 'fixture!&value' ] && [ -f codingtrials.py ] || exit 1
exit 17
MOCK
chmod +x 'mock python'
result=0
LEB_API_KEY='fixture!&value' CODINGTRIALS_PYTHON="$tmp/mock python" "$root/codingtrials.sh" report 'two words' || result=$?
[ "$result" = 17 ]
"$root/codingtrials.sh" --help > /dev/null
