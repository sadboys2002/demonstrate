#!/bin/zsh
# Pulls the design tokens from Penpot into the file the running app watches, so a change made in Penpot shows up in
# Demonstrate within a second or two, without a rebuild (docs/design-tool-plan.md, Tokens.swift).
#
# usage: design/tokens-pull.sh [--watch] [output file]
#   --watch   keep pulling every 2 seconds and write only when the tokens changed (Ctrl-C stops)
#   output    default ~/Library/Application Support/Demonstrate/tokens.json, which every copy of the app reads
#             (test runs excepted); `design/tokens-keep.sh` copies it into the repo when you like the result
#
# Penpot's 2.20 API answers get-file-tokens with the file's tokens as one JSON document, in the format the app reads.
# The access token comes from the macOS Keychain and is never printed. Store it once, copied to the clipboard (the
# interactive -w prompt cuts what you paste at 128 characters, and these tokens are longer):
#   security add-generic-password -U -a "$USER" -s penpot-demonstrate -w "$(pbpaste)" && pbcopy </dev/null
# PENPOT_URL and PENPOT_FILE_ID pick another instance or file.
set -e
HERE="${0:A:h}"   # inside a function zsh sets $0 to the function name
setopt pipefail
PENPOT_URL=${PENPOT_URL:-https://penpot.lab.orb.local}
PENPOT_FILE_ID=${PENPOT_FILE_ID:-a2940bc6-1b97-802d-8009-160a22243be9}
WATCH=0
[[ $1 == --watch ]] && { WATCH=1; shift }
OUT=${1:-"$HOME/Library/Application Support/Demonstrate/tokens.json"}

TOKEN=$(security find-generic-password -a "$USER" -s penpot-demonstrate -w 2>/dev/null) || {
  echo "No Penpot access token in the Keychain (service penpot-demonstrate). See the top of this script." >&2; exit 1; }
TOKEN=${TOKEN//[[:space:]]/}
mkdir -p "${OUT:h}"
TMP=$(mktemp "${OUT:h}/.tokens.XXXXXX")
trap 'rm -f "$TMP"' EXIT

pull() {
  local code
  code=$(curl -sk -m 10 -H "Authorization: Token $TOKEN" -H 'Accept: application/json' \
    "$PENPOT_URL/api/main/methods/get-file-tokens?file-id=$PENPOT_FILE_ID" -o "$TMP" -w '%{http_code}') || code=000
  if [[ $code != 200 ]]; then
    echo "$(date +%T) Penpot answered HTTP $code: $(head -c 200 "$TMP" 2>/dev/null)" >&2
    return 1
  fi
  # one stable shape (sorted keys, capital hex), so the file reads and diffs well; a reply without token sets is refused
  python3 -I "$HERE/tokens-normalize.py" "$TMP" || return 1
  if ! cmp -s "$TMP" "$OUT"; then
    cp "$TMP" "$OUT.new" && mv "$OUT.new" "$OUT"   # replace in one step: the app never reads half a file
    echo "$(date +%T) tokens updated -> $OUT"
  elif (( ! WATCH )); then
    echo "$(date +%T) tokens unchanged ($OUT)"
  fi
}

if (( WATCH )); then
  echo "Pulling tokens from $PENPOT_URL every 2 seconds into $OUT (Ctrl-C stops)"
  while true; do pull || true; sleep 2; done
else
  pull
fi
