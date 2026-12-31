"""Normalize names to simplified Chinese; preserves original evidence separately."""
import re,subprocess,sys
from pathlib import Path
BIN=Path(__file__).parent/'mac-app'/'HanSimplify'
def simplify(s):
    if not s:return ''
    if sys.platform=='win32':
        import ctypes as c
        size=len(s.encode('utf-16-le'))//2
        dest=c.create_unicode_buffer(size*2+2)
        if c.windll.kernel32.LCMapStringW(0x0804,0x02000000,s,size,dest,len(dest)):
            return dest.value
        return s
    try:
        r=subprocess.run([str(BIN),s],capture_output=True,text=True,check=True,timeout=4)
        return r.stdout.strip() or s
    except Exception:return s
def needs_translation(s):
    return bool(re.search(r'[\u3040-\u30ff\u31f0-\u31ff\uac00-\ud7afA-Za-z]',s))
def chinese_title(s):
    return bool(re.search(r'[\u3400-\u9fff]',s)) and not bool(re.search(r'[\u3040-\u30ff\u31f0-\u31ff\uac00-\ud7af]',s))
