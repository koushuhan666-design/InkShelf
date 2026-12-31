#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export APP="$PWD/build/墨架.app"
codesign --verify --strict "$APP"
for file in src/*.js src/opencomic/run.mjs; do node --check "$file"; done
python="$APP/Contents/Resources/runtime/bin/python3.12"
if [[ ! -x "$python" ]]; then python=/opt/homebrew/opt/python@3.12/bin/python3.12; fi
cd tests
for test in test_*.py; do
  echo "$test"
  "$python" -IB -c 'import sys,runpy;sys.path.insert(0,".");runpy.run_path(sys.argv[1])' "$test"
done
