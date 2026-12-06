#!/bin/zsh
# Compiles the bridge against the Forge jars built in vendor/forge.
# Produces bridge/build/classes and bridge/build/run.classpath.
set -e
ROOT="${0:A:h:h}"
JAVA_HOME="$ROOT/tools/jdk/Contents/Home"
FORGE_GUI_JAR=("$ROOT"/vendor/forge/forge-gui/target/forge-gui-*-SNAPSHOT.jar)
CP="$(cat "$ROOT/bridge/build/forge.classpath"):${FORGE_GUI_JAR[1]}"

# Forge reads its data folders from this file; the paths are absolute, so write it for wherever the project lives.
printf 'userDir=%s/engine/user\ncacheDir=%s/engine/cache\n' "$ROOT" "$ROOT" > "$ROOT/engine/forge.profile.properties"

rm -rf "$ROOT/bridge/build/classes"
mkdir -p "$ROOT/bridge/build/classes"
"$JAVA_HOME/bin/javac" -nowarn -Xlint:none --release 17 -d "$ROOT/bridge/build/classes" -cp "$CP" "$ROOT"/bridge/src/demonstrate/bridge/*.java
echo "$ROOT/bridge/build/classes:$CP" > "$ROOT/bridge/build/run.classpath"
echo "bridge built"
