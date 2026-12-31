"""Platform choices shared by the local server and processing workers."""
import os
import sys
import subprocess
from pathlib import Path

WINDOWS = sys.platform == 'win32'
ROOT = Path(__file__).resolve().parent
if WINDOWS:
    # JDK's bundled MSVC runtime is also visible to extension modules.
    _bin = ROOT / 'packages/jdk4py/java-runtime/bin'
    if _bin.is_dir():
        _dll_dir = os.add_dll_directory(str(_bin))

def home():
    override = os.environ.get('INKSHELF_COMMUNITY_HOME')
    if override:
        return Path(override)
    if WINDOWS:
        return Path(os.environ['LOCALAPPDATA']) / 'InkShelfCommunity'
    return Path.home() / 'Library/Application Support/InkShelfCommunity'

def lock(file):
    if WINDOWS:
        import msvcrt
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)

def command(*args, **kwargs):
    if WINDOWS:
        kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
        if kwargs.get('text'):
            kwargs.update(encoding='utf-8', errors='replace')
    return subprocess.run(*args, **kwargs)

def font(size):
    from PIL import ImageFont
    if WINDOWS:
        for family in ('msyh.ttc','simsun.ttc','Deng.ttf','arial.ttf'):
            try:
                return ImageFont.truetype(str(Path(os.environ['WINDIR'])/'Fonts'/family),size)
            except OSError:
                continue
        return ImageFont.load_default(size=size)
    return ImageFont.truetype('/System/Library/Fonts/STHeiti Medium.ttc',size)

def save_png(path, gray):
    import cv2 as cv
    ok, data = cv.imencode('.png', cv.cvtColor(gray,cv.COLOR_GRAY2BGR))
    if not ok:
        raise OSError('无法写入输入图像')
    path.write_bytes(data.tobytes())

def load_gray(path):
    import cv2 as cv
    import numpy as np
    return cv.imdecode(np.frombuffer(path.read_bytes(),np.uint8),cv.IMREAD_GRAYSCALE)

def upscayl(tools, models, name, scale, tile, src, dest, timeout):
    # Relative I/O avoids narrow-character filenames in native image loaders.
    binary = tools / ('upscayl.exe' if WINDOWS else 'upscayl')
    if WINDOWS:
        system=Path(os.environ['SystemRoot'])/'System32'
        if not all((system/name).is_file() for name in ('vulkan-1.dll','vcomp140.dll')):
            raise RuntimeError('请安装 Vulkan 驱动和 Visual C++ x64 运行库，或选择 Anime4K。')
    result = command([str(binary),'-m',str(models),'-n',name,'-z',str(scale),'-s',str(scale),
                      '-A','16','-t',str(tile),'-p','-i',src.name,'-o',dest.name],
                     cwd=src.parent,capture_output=True,timeout=timeout)
    if result.returncode or not dest.is_file():
        raise RuntimeError('OpenComic 处理失败，请核对显卡驱动和 Vulkan 支持。')
