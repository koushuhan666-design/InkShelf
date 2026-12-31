"""Check the Git index before publishing. No network or working-tree data is read."""
from pathlib import PurePosixPath
import re
import subprocess

def git(*args):
    return subprocess.check_output(['git', *args])

allowed={'.gitignore','Info.plist','LICENSE','build.sh','requirements.txt','requirements.lock'}
def permitted(name):
    path=PurePosixPath(name)
    if any(part in {'__pycache__','node_modules','packages','AmazonEdge','reading-sr'} or
           (part.startswith('.') and part not in {'.gitignore','.github'}) for part in path.parts):
        return False
    if name in allowed or path.suffix=='.md' and len(path.parts)==1:
        return True
    if name=='.github/workflows/windows-preview.yml':return True
    if path.parts[0] in {'docs','.github'}:
        return path.suffix=='.md'
    if path.parts[0]=='windows':
        return len(path.parts)==2 and path.name in {
            'InkShelf.cs','KeyWindow.cs','Setup.cs','app.manifest','InkShelf.exe.config',
            'build.py','selfcheck.py','wheels.json','README.md'}
    if path.parts[0] in {'tests','scripts'}:
        return name=='scripts/models.json' or path.suffix in {'.sh','.swift','.py'}
    if path.parts[0]=='src':
        if path.parent==PurePosixPath('src/opencomic'):
            return path.name in {'LICENSE','LICENSE_MODELS','package.json','package-lock.json','run.mjs'}
        return path.suffix in {'.js','.py','.swift','.glsl','.html','.css'}
    return False

patterns=[
    rb'(?<!#)/(?:Users|Volumes|home)/[^/\s]+',rb'smb:' rb'//[^/\s\x27\x22]+',rb'\b192\.168\.\d+\.\d+',
    rb'\b(?:github_pat_|gh[pousr]_)[a-zA-Z0-9_]{20,}',
    rb'\b(?:sk-(?:proj-)?|xox[baprs]-|AKIA|AIza)[a-zA-Z0-9_-]{18,}',
    rb'\b(?:api[_-]?key|access[_-]?token|smtp[_-]?pass|password)\b[\x22\x27]?\s*[:=]\s*[\x22\x27][a-zA-Z0-9+/_=-]{16,}[\x22\x27]',
    rb'-----BEGIN [A-Z ]*PRIVATE KEY-----',
    rb'https?://[^/\s]+:[^/\s]+@',
    rb'[\w.+-]+@(?!example\.invalid\b)[\w.-]+\.[a-zA-Z]{2,}\b',
]
blocked=0
entries=git('ls-files','--stage','-z').split(b'\0')[:-1]
for item in entries:
    spec,path=item.split(b'\t',1)
    mode,oid,stage=spec.decode().split()
    name=path.decode()
    if mode not in ('100644','100755') or stage!='0' or not permitted(name) or any(re.search(x,path,re.I) for x in patterns):
        print('Review unexpected index entry:',name)
        blocked+=1
        continue
    body=git('cat-file','blob',oid)
    # Ignore one NumPy matrix product, which resembles an address.
    if name=='src/periodic.py':
        body=body.replace(b'X' + b'@d.ravel()',b'X @ d.ravel()')
    if b'\0' in body or len(body)>512*1024 or any(re.search(x,body,re.I) for x in patterns):
        print('Review content before committing:',name)
        blocked+=1
if blocked or not entries:
    raise SystemExit(1)
print('Checked',len(entries),'index entries. Also review the staged diff manually.')
