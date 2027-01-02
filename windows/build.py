"""Build on Windows or cross-compile with .NET 8+, Python and Pillow."""
import hashlib, io, json, os, shutil, subprocess, sys, tarfile, tempfile, zipfile
from pathlib import Path
from PIL import Image, ImageDraw

root=Path(__file__).resolve().parents[1]
os.chdir(root)
out=root/'build/windows'
out.mkdir(exist_ok=True,parents=True)
cache=root/'build/cache'
cache.mkdir(exist_ok=True)
def download(url,sha):
    p=cache/sha
    if not p.is_file():
        subprocess.run(['curl','--proto','=https','--proto-redir','=https','-fsSL','--max-time','600','--retry','3',url,'-o',str(p)],check=True)
    with p.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=sha:raise ValueError('SHA256 mismatch: '+url)
    return p

def nuget(name,version,sha,dest):
    url=f'https://api.nuget.org/v3-flatcontainer/{name}/{version}/{name}.{version}.nupkg'
    with zipfile.ZipFile(download(url,sha)) as z:z.extractall(dest)
    return dest

def icon(path):
    a=Image.new('RGBA',(1024,1024))
    d=ImageDraw.Draw(a)
    d.rounded_rectangle((72,72,952,952),198,'#165243')
    for x,dx in [(278,0),(414,0),(550,0),(762,-92)]:
        for px,py in [(x,739),(x+dx,285)]:d.ellipse((px-29,py-29,px+29,py+29),'#fffbea')
        d.line((x,739,x+dx,285),'#fffbea',59)
    a.save(path,format='ICO',sizes=[(n,n) for n in [16,24,32,48,64,128,256]])

def compile_exe(exe,sources,extra=()):
    libs=[ref/(i+'.dll') for i in ['mscorlib','System','System.Windows.Forms','System.Drawing','System.Core','System.Web.Extensions','System.IO.Compression','Facades/System.Runtime','Facades/System.Runtime.InteropServices.WindowsRuntime']]
    libs+=list(sdk.glob('Windows.Foundation.*.winmd'))+[wv/'lib/net462'/file for file in wvlibs]
    subprocess.run(['dotnet',compiler,'-nologo','-noconfig','-nostdlib+','-target:winexe','-platform:x64','-deterministic','-optimize+',
        '-win32manifest:windows/app.manifest','-win32icon:'+str(out/'logo.ico'),'-out:'+str(exe),
        *['-r:'+str(i) for i in libs],*sources,*extra],check=True)

def pack(folder,target):
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for p in sorted(folder.rglob('*')):
            if p.is_file():
                rel=p.relative_to(folder).as_posix()
                info=zipfile.ZipInfo(rel,date_time=(2026,1,1,0,0,0))
                info.compress_type=zipfile.ZIP_DEFLATED
                with p.open('rb') as src,z.open(info,'w') as dest:shutil.copyfileobj(src,dest)
    with zipfile.ZipFile(target) as z:
        if z.testzip():raise RuntimeError('Archive verification failed')

def prepare(dest):
    app=dest/'app'
    app.mkdir()
    for file in (root/'src').iterdir():
        if file.suffix in ('.py','.html','.css','.js','.glsl'):
            s=file.read_text(encoding='utf-8')
            if file.name=='shelf.html':
                s=s.replace('⌘','Ctrl+').replace('用访达选择文件夹','选择文件夹').replace('通过系统身份验证','通过 Windows 11 的 Windows Hello 验证')
                s=s.replace('系统凭据存储','Windows 凭据管理器').replace('Anime4K 2×','Anime4K 2× · CPU').replace('OpenComic 2×','OpenComic 2× · Vulkan')
                s=s.replace('请勿分享密钥。','Windows 10 无法直接查看，可用加密迁移工具备份。请勿分享密钥。')
            (app/file.name).write_text(s,encoding='utf-8')
    for f in ('LICENSE','PRIVACY.md','THIRD_PARTY.md','README.md','windows/README.md','windows/wheels.json','windows/InkShelf.exe.config'):
        shutil.copyfile(f,dest/('Windows.md' if f=='windows/README.md' else Path(f).name))
    for file in wvlibs:shutil.copyfile(wv/'lib/net462'/file,dest/file)
    shutil.copyfile(wv/'runtimes/win-x64/native/WebView2Loader.dll',dest/'WebView2Loader.dll')
    for file in ('LICENSE.txt','NOTICE.txt'):shutil.copyfile(wv/file,dest/('WebView2-'+file))
    runtime=download('https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip','52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964')
    with zipfile.ZipFile(runtime) as z:z.extractall(dest/'python')
    (dest/'python/python314._pth').write_text('python314.zip\n.\n../app\n../app/packages\n',encoding='ascii')
    for url,sha,size in json.loads(Path('windows/wheels.json').read_text()):
        whl=download(url,sha)
        if whl.stat().st_size!=size:raise IOError('Wheel length mismatch')
        with zipfile.ZipFile(whl) as z:
            for member in z.namelist():
                if '.data/' in member:
                    if '.data/scripts/' not in member:raise ValueError(member)
                    continue
                z.extract(member,app/'packages')
    tools=app/'opencomic'
    tools.mkdir()
    for f in ['LICENSE','LICENSE_MODELS']:shutil.copyfile(root/'src/opencomic'/f,tools/f)
    binary=download('https://registry.npmjs.org/opencomic-ai-bin/-/opencomic-ai-bin-1.6.5.tgz','838048b5f2d63a53bbd76804d875d35c63993bb83ac3dec9cc2a9d3c7362310c')
    with tarfile.open(binary) as tar:
        with tar.extractfile('package/win/x64/upscayl/upscayl-bin.exe') as f:
            (tools/'upscayl.exe').write_bytes(f.read())
    for rel,sha in json.loads(Path('scripts/models.json').read_text()).items():
        if '/' in rel and not rel.startswith('upscale/'):continue
        path=rel if '/' in rel else 'descreen/models/'+rel
        url='https://raw.githubusercontent.com/ollm/opencomic-ai-models/d4b4d4e37c7733427a1a8b826d16394703f9a262/models/'+path
        destfile=tools/'models'/rel
        destfile.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(download(url,sha),destfile)
    subprocess.run([sys.executable,'-B','-X','utf8','scripts/samples.py',app],check=True)
    shutil.copyfile('windows/selfcheck.py',app/'selfcheck.py')
    compile_exe(dest/'InkShelf.exe',['windows/InkShelf.cs','windows/KeyWindow.cs'])

if __name__=='__main__':
    compiler=nuget('microsoft.net.compilers.toolset','4.12.0','fe24ef31a6ffcb7c49383d2fd362763dee291ad9b9d98cc0c19ef80203b99ebc',out/'roslyn')/'tasks/netcore/bincore/csc.dll'
    ref=nuget('microsoft.netframework.referenceassemblies.net48','1.0.3','8a7e348538e7eb91351696911689f49e3d4f63f8bab517432bbe159b8b1104a2',out/'refs')/'build/.NETFramework/v4.8'
    sdk=nuget('microsoft.windows.sdk.contracts','10.0.19041.1','7dc674587605f02b0b22266071834dd6e23efaeed0d615c2a7f1c2601c18698d',out/'winrt')/'ref/netstandard2.0'
    wv=nuget('microsoft.web.webview2','1.0.3537.50','5ea526bbd728adda0da4d31219267e96460494a427e4894c4e09d9f320f4b9aa',out/'wv')
    wvlibs=['Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll']
    icon(out/'logo.ico')
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        dest=Path(tmp)
        prepare(dest)
        inventory=out/'installed-files.txt'
        with inventory.open('w',encoding='utf-8',newline='\n') as manifest:
            for item in sorted(dest.rglob('*')):
                if not item.is_file():continue
                with item.open('rb') as stream:
                    digest=hashlib.file_digest(stream,'sha256').hexdigest()
                manifest.write(digest+'  '+item.relative_to(dest).as_posix()+'\n')
        compile_exe(dest/'Uninstall.exe',['windows/Uninstall.cs','windows/InstallFiles.cs','windows/Inventory.cs'],
                    ['-resource:'+str(inventory)+',InstalledFiles'])
        pack(dest,out/'InkShelf.zip')
    compile_exe(out/'InkShelf-Setup-x64.exe',['windows/Setup.cs','windows/InstallFiles.cs'],['-resource:'+str(out/'InkShelf.zip')+',InkShelf.zip'])
    print('Built',out/'InkShelf-Setup-x64.exe')
