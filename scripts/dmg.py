"""Create the Finder drag-and-drop image after bundling and testing."""
import os
from pathlib import Path
import plistlib
import subprocess
import dmgbuild

os.chdir(Path(__file__).resolve().parents[1])
app = Path("build/墨架.app").resolve()
res = app / "Contents/Resources"
info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
name = info["CFBundleDisplayName"] + ".app"
image = Path("build") / f'InkShelf-Kindle-{info["CFBundleShortVersionString"]}-arm64.dmg'
if not (res / "runtime/bin/python3.12").is_file():
    raise SystemExit("Run scripts/bundle_mac.py first")
subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
subprocess.run(["xcrun", "swift", "scripts/installer.swift"], check=True)
dmgbuild.build_dmg(str(image.resolve()), "墨架 Kindle", settings={
    "files": [(str(app), name)], "symlinks": {"Applications": "/Applications"},
    "icon_locations": {name: (165, 188), "Applications": (495, 188)},
    "window_rect": ((180, 140), (660, 370)), "icon_size": 104, "text_size": 13,
    "background": str(Path("build/installer.png").resolve()),
    "icon": str(res / "InkShelf.icns"), "format": "ULFO", "filesystem": "HFS+",
})
print(image)
