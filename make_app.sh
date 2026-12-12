#!/bin/zsh
# Builds a standalone build/Demonstrate.app: the app, a Java runtime, the bridge and Forge's jars, Forge's card data
# and the test decks, all inside the app, so it runs from anywhere (drag it to /Applications) without this folder.
# What it writes (Forge's preferences and card cache, imported decks, the engine's log) goes to
# ~/Library/Application Support/Demonstrate. Rebuild it after changing the app, the bridge or Forge.
# usage: ./make_app.sh [output folder, default build]
set -e
ROOT="${0:A:h}"
OUT="${1:-$ROOT/build}"
APP="$OUT/Demonstrate.app"
cd "$ROOT"
bridge/build.sh >/dev/null
(cd app && swift build -c release 2>&1 | tail -1)

rm -rf "$APP"
P="$APP/Contents/Resources/demonstrate"
mkdir -p "$APP/Contents/MacOS" "$P/lib" "$P/bridge"
cp app/.build/release/Demonstrate "$APP/Contents/MacOS/Demonstrate"
cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Demonstrate</string>
  <key>CFBundleDisplayName</key><string>Demonstrate</string>
  <key>CFBundleIdentifier</key><string>local.demonstrate</string>
  <key>CFBundleExecutable</key><string>Demonstrate</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$(git rev-parse --short HEAD)</string>
  <key>CFBundleVersion</key><string>$(git rev-list --count HEAD)</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
EOF

# the Java runtime, without what only building Java needs
rsync -a --exclude jmods --exclude include --exclude man --exclude demo --exclude lib/src.zip \
  tools/jdk/Contents/Home/ "$P/jdk/"

# the bridge's classes and every jar of its classpath, listed by name in the classpath's order
: > "$P/classpath.txt"
for entry in ${(s.:.)$(cat bridge/build/run.classpath)}; do
  if [[ -d $entry ]]; then
    name=classes
    rsync -a "$entry/" "$P/lib/$name/"
  else
    name=${entry:t}
    [[ -e $P/lib/$name ]] && name="${${entry:h}:t}-$name"   # two jars of one name from different folders
    cp "$entry" "$P/lib/$name"
  fi
  echo $name >> "$P/classpath.txt"
done

# Forge's card data, without Adventure mode and the music, which a Commander game never reads
rsync -a --exclude adventure --exclude music vendor/forge/forge-gui/res/ "$P/res/"
rsync -a decks/ "$P/decks/"
rsync -a bridge/data "$P/bridge/"
# the design tokens (colors), which Tokens reads at launch; a tokens.json in Application Support/Demonstrate overrides them
cp app/Resources/demonstrate.tokens.json "$P/"

# a first build on this Mac takes along the decks imported with ./run.sh
HOME_DIR="$HOME/Library/Application Support/Demonstrate"
if [[ ! -d "$HOME_DIR/engine/user" && -d engine/user/decks/commander ]]; then
  mkdir -p "$HOME_DIR/engine/user/decks"
  rsync -a engine/user/decks/commander "$HOME_DIR/engine/user/decks/"
fi

codesign --force --sign - "$APP" 2>/dev/null || true
echo "built $APP ($(du -sh "$APP" | cut -f1)), version $(git rev-parse --short HEAD)"
