#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
py=/opt/homebrew/opt/python@3.12/bin/python3.12
if [[ $(uname -m) != arm64 || $(sw_vers -productVersion | cut -d. -f1) -lt 15 || ! -x "$py" ]]; then
  echo "Requires Apple Silicon, macOS 15+ and Homebrew python@3.12" >&2
  exit 1
fi
xcrun --find swiftc >/dev/null
node -e 'if (Number(process.versions.node.split(".")[0]) < 22) process.exit(1)'
mkdir -p build/cache
stage=$(mktemp -d "$PWD/build/stage.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
app="$stage/墨架.app"
res="$app/Contents/Resources"
mkdir -p "$app/Contents/MacOS" "$res/mac-app" "$res/opencomic" "$stage/InkShelf.iconset"
cp Info.plist "$app/Contents/"
cp src/*.{py,js,css,html,glsl} "$res/"
cp src/opencomic/{run.mjs,package.json,package-lock.json,LICENSE,LICENSE_MODELS} "$res/opencomic/"
cp LICENSE THIRD_PARTY.md "$res/"
echo "1/4  Python dependencies"
"$py" -IB -m pip install --disable-pip-version-check --require-hashes --only-binary=:all: --no-compile --target "$res/packages" -r requirements.lock
echo "2/4  OpenComic engines and models"
"$py" -IB scripts/assets.py "$res/opencomic" build/cache
(cd "$res/opencomic" && npm ci --ignore-scripts --no-audit --no-fund)
echo "3/4  Offline sample books and application icon"
"$py" -IB -c 'import sys,runpy; sys.path.insert(0,sys.argv[1]+"/packages"); runpy.run_path("scripts/samples.py")' "$res"
xcrun swift scripts/icon.swift "$stage/InkShelf.iconset"
iconutil -c icns "$stage/InkShelf.iconset" -o "$res/InkShelf.icns"
echo "4/4  Native application"
xcrun swiftc -O -target arm64-apple-macos15.0 src/mac-app/HanSimplify.swift -o "$res/mac-app/HanSimplify"
xcrun swiftc -O -target arm64-apple-macos15.0 src/InkShelf.swift -o "$app/Contents/MacOS/InkShelf"
codesign --force --sign - --timestamp=none "$app"
codesign --verify --strict "$app"
if [[ -e build/墨架.app ]]; then
  mv build/墨架.app "$stage/previous.app"
fi
mv "$app" build/
echo "Built build/墨架.app"
