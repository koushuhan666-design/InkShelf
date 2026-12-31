"""Verify OpenComic weights and extract only the two required npm package entries."""
import hashlib, json, subprocess, sys, tarfile, shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

out, cache = map(Path,sys.argv[1:])
cache.mkdir(exist_ok=True, parents=True)
rev = 'd4b4d4e37c7733427a1a8b826d16394703f9a262'
url = f'https://raw.githubusercontent.com/ollm/opencomic-ai-models/{rev}/models/'

def download(address, digest):
    file = cache / digest
    for attempt in range(2):
        if not file.exists():
            subprocess.run(['curl','-fLSs','--proto','=https','--retry','3','--max-time','300',
                            '-o',str(file),address],check=True)
        with file.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest() == digest:
                return file
        file.unlink()
    raise ValueError(f'Invalid SHA-256 for {address}')

def fetch(pair):
    name, digest = pair
    relative = name if '/' in name else 'descreen/models/' + name
    target = out / 'models' / relative
    target.parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(download(url + relative, digest),target)
    if relative != name:
        (out/'models'/name).symlink_to(relative)

weights = json.loads(Path(__file__).with_name('models.json').read_text())
with ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(fetch,weights.items()))
archive = download('https://registry.npmjs.org/opencomic-ai-bin/-/opencomic-ai-bin-1.6.5.tgz',
                   '838048b5f2d63a53bbd76804d875d35c63993bb83ac3dec9cc2a9d3c7362310c')
with tarfile.open(archive) as tar:
    for path,name in [('mac/arm64/upscayl/upscayl-bin.app','upscayl'),('dist/index.mjs','official.mjs')]:
        member = tar.getmember('package/' + path)
        if not member.isfile():
            raise ValueError('Missing archive entry')
        with tar.extractfile(member) as f, (out/name).open('xb') as dest:
            shutil.copyfileobj(f,dest)
(out/'upscayl').chmod(0o755)
subprocess.run(['codesign','--force','--sign','-','--timestamp=none',out/'upscayl'],check=True)
