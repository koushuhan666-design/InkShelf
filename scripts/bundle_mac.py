"""Embed a relocatable CPython in a fresh build/墨架.app and seal the app."""
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
app = root / "build/墨架.app"
res = app / "Contents/Resources"
packages = res / "packages"
source = Path(sys.argv[1]).resolve()
runtime = res / "runtime"
stdlib = "lib/python3.12"
if not (source / "bin/python3.12").is_file() or not (res / "server.py").is_file():
    raise SystemExit("Expected standalone Python 3.12 and a fresh app from build.sh")
(runtime / "bin").mkdir(parents=True)
shutil.copy2(source / "bin/python3.12", runtime / "bin")
shutil.copytree(source / stdlib, runtime / stdlib, ignore=shutil.ignore_patterns(
    "site-packages", "config-3.12-*", "__pycache__", "*.pyc", "tkinter", "_tkinter*",
    "idlelib", "ensurepip", "turtledemo"))
for config in (runtime / stdlib).glob("_sysconfigdata_*.py"):
    content = config.read_text().replace(str(source), "/opt/inkshelf-runtime")
    config.write_text(content + """
import sys
build_time_vars = {k: v.replace("/opt/inkshelf-runtime", sys.prefix)
                   if isinstance(v, str) else v for k, v in build_time_vars.items()}
""")
# No pip entry points, document layout analysis or LLM extraction in the app.
for pattern in ("bin", "pymupdf/layout", "pymupdf_layout-*.dist-info",
                "pymupdf4llm", "pymupdf4llm-*.dist-info", "onnxruntime", "onnxruntime-*.dist-info"):
    for folder in packages.glob(pattern):
        shutil.rmtree(folder)
shutil.copyfile(root / "THIRD_PARTY.md", res / "THIRD_PARTY.md")
shutil.copyfile(root / "docs/mac.md", res / "mac.md")
for item in [app, *app.rglob("*")]:
    if item.is_symlink():
        if not item.resolve(strict=True).is_relative_to(app):
            raise SystemExit(f"External link in app: {item.name}")
        continue
    item.chmod(0o755 if item.is_dir() or item.stat().st_mode & 0o111 else 0o644)
    if item.is_file():
        data = item.read_bytes()
        for path in (str(Path.home()), str(root), str(source)):
            if path.encode() in data or path.encode("utf-16le") in data:
                raise SystemExit(f"Local path in {item.relative_to(app)}")
subprocess.run(["codesign", "--force", "--sign", "-", "--timestamp=none", app], check=True)
subprocess.run(["codesign", "--verify", "--strict", "--deep", app], check=True)
