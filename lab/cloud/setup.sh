#!/bin/bash
# Builds Forge with this project's patches, and the bridge, on a Linux machine (a cloud container or GitHub Actions).
# Follows "Setting up a fresh clone" in README.md. usage: lab/cloud/setup.sh
# Needs git, Maven, zsh and a JDK 17: JAVA_HOME if it is one, else the system's (installed with apt when missing).
set -e
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FORGE_COMMIT=71f1d26221218f88270a59de611bb846335119cb
export LC_ALL=C.UTF-8   # the sources are UTF-8; javac reads them in the locale's encoding
cd "$ROOT"

SUDO=; [ "$(id -u)" = 0 ] || SUDO=sudo
need=()
command -v zsh >/dev/null || need+=(zsh)
if [ -z "$JAVA_HOME" ] || ! "$JAVA_HOME/bin/javac" -version 2>&1 | grep -q 'javac 17'; then
  JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
  [ -x "$JAVA_HOME/bin/javac" ] || need+=(openjdk-17-jdk-headless)
fi
if [ ${#need[@]} -gt 0 ]; then
  $SUDO apt-get install -y "${need[@]}" >/dev/null 2>&1 || { $SUDO apt-get update >/dev/null 2>&1 || true; $SUDO apt-get install -y "${need[@]}" >/dev/null; }
fi
mkdir -p tools/jdk/Contents bridge/build
ln -sfn "$JAVA_HOME" tools/jdk/Contents/Home
export JAVA_HOME

if ! ls vendor/forge/forge-gui/target/forge-gui-*-SNAPSHOT.jar >/dev/null 2>&1; then
  mkdir -p vendor/forge
  cd vendor/forge
  [ -d .git ] || git init -q
  git fetch -q --depth 1 https://github.com/Card-Forge/forge "$FORGE_COMMIT"
  git checkout -qf FETCH_HEAD
  git apply "$ROOT"/patches/*.patch
  mvn -q -B -T 4 -Dmaven.repo.local="$ROOT/tools/m2" -pl forge-gui -am -DskipTests install
  cd "$ROOT"
fi
# An absolute outputFile: every module writes one, forge-gui (the bridge's) last.
[ -s bridge/build/forge.classpath ] || (cd vendor/forge && mvn -q -B -Dmaven.repo.local="$ROOT/tools/m2" -pl forge-gui -am \
  org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath -Dmdep.includeScope=runtime -Dmdep.outputFile="$ROOT/bridge/build/forge.classpath")
bridge/build.sh
