#!/bin/zsh
# Keeps the tokens you tuned: copies the override the app watches (what design/tokens-pull.sh writes) over the app's
# own token file, app/Resources/demonstrate.tokens.json, ready to commit. Then the override is removed, since the app
# now ships the same values; pass --leave to keep it.
#
# usage: design/tokens-keep.sh [--leave] [override file, default ~/Library/Application Support/Demonstrate/tokens.json]
set -e
ROOT="${0:A:h:h}"
LEAVE=0
[[ $1 == --leave ]] && { LEAVE=1; shift }
SRC=${1:-"$HOME/Library/Application Support/Demonstrate/tokens.json"}
DEST="$ROOT/app/Resources/demonstrate.tokens.json"
[[ -f $SRC ]] || { echo "No override at $SRC: nothing to keep." >&2; exit 1 }
python3 -I "$ROOT/design/tokens-normalize.py" "$SRC" "$DEST"
(( LEAVE )) || rm "$SRC"
cd "$ROOT" && git --no-pager diff --stat -- app/Resources/demonstrate.tokens.json
echo "Kept in $DEST. Rebuild with make_app.sh for the packaged app to carry it."
