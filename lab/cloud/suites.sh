#!/bin/bash
# Runs test suites one after another, without the parts that drive the Mac app. usage: lab/cloud/suites.sh SUITE ...
# Each suite's output goes to build/suites/SUITE.log. Exits 1 if one failed.
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
export LC_ALL=C.UTF-8
mkdir -p build/suites
bad=0
for suite in "$@"; do
  case $suite in
    draft_test) parts="sets draft seed deck game tournament cube mycube errors";;
    import_test) parts="moxfield arena_companion archidekt_background plain_friends mtgo_doctor mdfc_split errors count_101 count_99 manage";;
    planechase_test) parts="bridge";;
    *) parts="";;
  esac
  start=$SECONDS
  # -k: a suite that dies on an error can leave its reader thread, and so itself, running
  timeout -k 10 1500 python3 -I -u "bridge/$suite.py" $parts > "build/suites/$suite.log" 2>&1
  code=$?
  echo "$suite: $([ $code = 0 ] && echo passed || echo "FAILED (exit $code)"), $((SECONDS - start)) s"
  if [ $code != 0 ]; then
    bad=1
    grep -A3 -E 'FAIL|Error|TIMEOUT' "build/suites/$suite.log" | head -40
    echo "--- the end of its output"; tail -40 "build/suites/$suite.log" | cut -c1-300
    echo "::error title=$suite::$(grep -E 'FAIL|Error|TIMEOUT' "build/suites/$suite.log" | head -5 | sed 's/%/%25/g' | awk '{printf "%s%%0A", $0}')"
  fi
done
exit $bad
