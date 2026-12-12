#!/bin/zsh
# Keeps the tokens you tuned: copies the override the app watches (what design/tokens-pull.sh writes) over the app's
# own token file, app/Resources/demonstrate.tokens.json, ready to commit. Then the override is removed, since the app
# now ships the same values; pass --leave to keep it.
#
# The override replaces the whole file. If it lacks tokens the repo file has (roles added in code and never pushed to
# Penpot, say), keeping it would drop them: the script lists them and stops. Run design/tokens-push.sh first so Penpot
# has them, or pass --force if they are meant to go.
#
# usage: design/tokens-keep.sh [--leave] [--force] [override file, default ~/Library/Application Support/Demonstrate/tokens.json]
set -e
ROOT="${0:A:h:h}"
LEAVE=0
FORCE=0
while [[ $1 == --* ]]; do
  case $1 in
    --leave) LEAVE=1 ;;
    --force) FORCE=1 ;;
    *) echo "Unknown option $1" >&2; exit 2 ;;
  esac
  shift
done
SRC=${1:-"$HOME/Library/Application Support/Demonstrate/tokens.json"}
DEST="$ROOT/app/Resources/demonstrate.tokens.json"
[[ -f $SRC ]] || { echo "No override at $SRC: nothing to keep." >&2; exit 1 }
python3 -I - "$SRC" "$DEST" "$FORCE" <<'PY' || exit 1
import json, sys
def names(path):
    out = {}
    def walk(n, p):
        for k, v in n.items():
            if k.startswith("$") or not isinstance(v, dict): continue
            q = f"{p}.{k}" if p else k
            if "$value" in v: out[q] = str(v["$value"])
            else: walk(v, q)
    doc = json.load(open(path))
    for s, node in doc.items():
        if not s.startswith("$") and isinstance(node, dict): walk(node, "")
    return out
new, old = names(sys.argv[1]), names(sys.argv[2])
gone = sorted(set(old) - set(new))
print(f"{len(set(new) - set(old))} tokens added, {sum(new[k] != old[k] for k in new if k in old)} changed, {len(gone)} removed")
if gone and sys.argv[3] != "1":
    print("Keeping this would drop tokens the repo file has:", file=sys.stderr)
    for n in gone[:40]: print("  " + n, file=sys.stderr)
    if len(gone) > 40: print(f"  ... and {len(gone) - 40} more", file=sys.stderr)
    print("Nothing was changed. Run design/tokens-push.sh so Penpot has them, pull again, then keep; or pass --force.", file=sys.stderr)
    sys.exit(1)
PY
python3 -I "$ROOT/design/tokens-normalize.py" "$SRC" "$DEST"
(( LEAVE )) || rm "$SRC"
cd "$ROOT" && git --no-pager diff --stat -- app/Resources/demonstrate.tokens.json
echo "Kept in $DEST. Run design/tokens-scan.py --sync-code so the code's fallbacks match. Rebuild with make_app.sh for the packaged app to carry it."
