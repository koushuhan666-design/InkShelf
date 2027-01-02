"""InkShelf, started and stopped by the companion window."""
import errno, subprocess
import os, sys, time, json, sqlite3, io, secrets, shutil, uuid, re, threading, tempfile, hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/'packages')]
from flask import Flask, request, send_file, abort, jsonify
from PIL import Image, ImageFilter, ImageOps
from waitress import create_server
import unicodedata
import vault,desktop,sr_store
import engine, epub_limit, v4, reader, enrich, kindle_mail
os.umask(0o077)
HOME=desktop.home()
HOME.mkdir(exist_ok=True,parents=True)

v4.cache=HOME/'cache-v4'
app=Flask(__name__,static_folder=None)
app.config['MAX_CONTENT_LENGTH']=4*1024**3
import ink_jobs,cugan
run=ThreadPoolExecutor(1)
changes=threading.RLock()
print_queue=ink_jobs.Queue(sys.modules[__name__])
key=secrets.token_urlsafe(30)
port=0
unlocked={}
cover_keys={}
cover_expiry={}
COVER_SECONDS=10
index=None
def connect():
    if index is None:raise RuntimeError('未打开加密书库')
    return index.connect()
def sql(cmd,*params):
    with connect() as con:
        con.row_factory=sqlite3.Row
        return [dict(r) for r in con.execute(cmd,params)]
def uid(): return uuid.uuid4().hex
def first(q,*args):
    a=sql(q,*args)
    if not a:abort(404)
    return a[0]
def book(i):return first('select * from active_books where id=?',i)
def location(i):return first('select * from locations where id=?',i)
def active():return first('select * from locations where active=1')
def ishere(loc):
    try:
        p=Path(loc['path'])
        return p.is_dir() and not p.is_symlink() and (p/'.inkshelf-id').read_text().strip()==loc['id']
    except (OSError,ValueError):return False
class Problem(Exception):pass
def base(loc):
    if not ishere(loc):raise Problem('存储位置离线。请重新接入硬盘或挂载网盘，文件不会改存到别处。')
    return Path(loc['path'])
def book_directory(b):
    p=base(location(b['loc']))/b['id']
    if p.is_symlink() or not p.is_dir():raise Problem('找不到这本书。请确认网盘文件已下载，目录没有被移动。')
    return p

def managed_assets(b,p):
    assets={b['source']:b['digest'],'blur.jpg':None}
    if (p/'cover.jpg').exists():assets['cover.jpg']=None
    assets.update((record['name'],record['digest']) for record in json.loads(b['exports']))
    return assets

def folder(b):
    if b['demo']:return ROOT/'samples'/b['id']
    p=book_directory(b)
    if b['private'] or vault.sealed(p) or sql('select id from protected_ids where id=?',b['id']):
        if not vault.sealed(p):
            with changes:
                if not vault.sealed(p):vault.migrate(p,managed_assets(b,p))
        return vault.Locker(p)
    return p
def dest(b):
    if b['demo']:return HOME/'samples'/b['id']
    return folder(b)
def save_root(path):
    p=path.resolve(strict=True)
    if not p.is_dir():raise Problem('请选择文件夹。')
    # The private subfolder and marker prevent writing into an unmounted volume.
    for loc in sql('select * from locations'):
        if p==Path(loc['path']) or p/'墨架书库'==Path(loc['path']):
            base(loc);return loc['id']
        if p.is_relative_to(loc['path']):raise Problem('请不要在书库内部新建书库。')
    if p.is_relative_to(ROOT.parent if desktop.WINDOWS else ROOT.parent.parent):raise Problem('请选择应用外的文件夹。')
    lib=p/'墨架书库'
    if lib.exists():raise Problem('此处已有同名目录，请另外选择空位置，避免覆盖。')
    identifier=uid()
    lib.mkdir(mode=0o700)
    (lib/'.inkshelf-id').write_text(identifier)
    sql('insert into locations values(?,?,0)',identifier,str(lib))
    return identifier
def visible_exports(b,private_map=None):
    files=json.loads(b['exports'])
    if not any('members' in f for f in files):return files
    if private_map is None:private_map={x['id']:x['private'] for x in sql('select id,private from active_books')}
    return [f for f in files if 'members' not in f or all(private_map.get(i)==b['private'] for i in f['members'])]

def output_asset(b,record):
    directory=dest(b)
    if record.get('sealed') and not isinstance(directory,vault.Locker):
        return vault.Asset(directory,record['name'])
    return directory/record['name']

def preflight_asset(directory,name,expected):
    raw=directory/name
    sealed=vault.Asset(directory,name)
    if raw.is_symlink() or sealed.is_symlink():raise Problem('书库文件链接已变化。')
    if not raw.is_file() and not sealed.is_file():
        raise Problem('原稿或成品缺失，未切换书架。请将文件恢复至原位置或等待同步完成再试。')
    if expected:
        for item in (raw,sealed):
            if item.is_file():
                with item.open('rb') as f:
                    if hashlib.file_digest(f,'sha256').hexdigest()!=expected:
                        raise Problem('原稿或成品已变化，未切换书架。请恢复原文件后重试。')

def protect_collections(member):
    # A compilation belongs to its first chapter on disk, which may be on another drive.
    pending=[]
    for owner in sql('select * from books where demo=0'):
        if owner['id']==member:continue
        records=json.loads(owner['exports'])
        targets=[f for f in records if member in f.get('members',[]) and len(f['members'])>1]
        if not targets:continue
        if owner['status'] in ('制作中','排队中'):raise Problem('含此章节的作品仍在制作，请完成后重试。')
        directory=book_directory(owner)
        for f in targets:preflight_asset(directory,f['name'],f.get('digest'))
        pending.append((owner,directory,records,targets))
    for owner,directory,records,targets in pending:
        for record in targets:
            vault.protect_file(directory,record['name'],record['digest'])
            record['sealed']=True
        sql('update books set exports=? where id=?',json.dumps(records),owner['id'])


def init(secret=None, *, native_windows=False):
    global index,instance,sessionpath
    if secret is None and not native_windows:raise RuntimeError('需要由墨架启动')
    instance=(HOME/'.running').open('a+b')
    desktop.lock(instance)
    if native_windows:
        import win_store
        secret=win_store.library_key(HOME)
    vault.setup(secret)
    sr_store.init(HOME)
    index=vault.Index(HOME)
    sessionpath=HOME/'.scratch'
    if sessionpath.is_dir() and not sessionpath.is_symlink():
        for p in sessionpath.glob('ink-*'):
            if p.is_dir() and not p.is_symlink():shutil.rmtree(p,ignore_errors=True)
    sessionpath.mkdir(mode=0o700,exist_ok=True)
    if sessionpath.is_symlink():raise OSError()
    tempfile.tempdir=str(sessionpath)
    sql('create table if not exists last_jobs(id text primary key, stamp real)')
    sql('create table if not exists variants(member text primary key,groupid text)')
    sql('create table if not exists descriptions(id text primary key,info text)')
    sql('create table if not exists reader_preference(id integer primary key,version text)')
    sql('create table if not exists reading_modes(key text primary key, direction text, layout text, stamp integer)')
    sql('create table if not exists view_settings(id integer primary key,opts text,stamp integer)')
    sql('create table if not exists offsets(key text primary key,frac real,stamp integer)')
    sql('create table if not exists positions(key text primary key,page integer,settings text,stamp integer)')
    sql('create table if not exists locations(id text primary key,path text unique,active integer)')
    sql('''create table if not exists books(id text primary key,title text,series text,private integer,
        loc text,source text,pages integer,bytes integer,demo integer,status text,progress text,
        exports text,created real,digest text)''')
    sql('create table if not exists prefs(id integer primary key,demos integer)')
    if not sql('select * from locations'):
        local=HOME/'本机书库';local.mkdir(exist_ok=True)
        (local/'.inkshelf-id').write_text('local')
        sql('insert into locations values(?,?,1)','local',str(local))
    if not sql('select * from prefs'):
        for n,(code,title,series,priv) in enumerate(json.loads((ROOT/'samples/catalog.json').read_text())):
            s=ROOT/'samples'/code/'sample.cbz'
            sql('insert or ignore into books values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',code,title,series,priv,'local',s.name,engine.source_count(s),s.stat().st_size,1,'待制作','','[]',100-n,code)
        sql('insert into prefs values(1,0)')
    sql("update books set status='已中断',progress='上次发送中断，请先核对邮箱，避免重复提交' where status='制作中' and progress like '发送%'")
    sql("update books set status='已中断',progress='可重新制作' where status in ('制作中','排队中')")
    sql('create table if not exists protected_ids(id text primary key)')
    sql('insert or ignore into protected_ids select id from books where private=1 and demo=0')
    sql('create table if not exists workflow(id integer primary key, prefs text)')
    sql('create table if not exists tones(shelf text, name text, edition text, tuning text, primary key(shelf,name))')
    sql('create table if not exists appearance(id integer primary key, theme text)')
    sql('create table if not exists hidden_chapters(member text,a integer,z integer,primary key(member,a,z))')
    sql('create table if not exists removed_works(member text primary key, batch text, removed real)')
    sql('create view if not exists active_books as select * from books where id not in (select member from removed_works)')
    sql('''create table if not exists submissions(
        recipient_key text, member text, first_page integer, last_page integer, stamp integer, partial integer,
        primary key(recipient_key,member,first_page,last_page))''')
    print_queue.restore()

def check_name(s):
    if not isinstance(s,str) or not s.strip():raise Problem('请填写书名。')
    return s.strip()[:100]
def preview(img,blur):
    img=img.convert('RGB')
    if blur:
        img=img.resize((5,7),Image.Resampling.BOX).resize((240,336),Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(20))
    else:img.thumbnail((560,780))
    buf=io.BytesIO();img.save(buf,'JPEG',quality=89);buf.seek(0);return buf
def insert(f,loc,priv,title,series,grouping="auto",volume="",ordinal=0,chapter_plan=None):
    ext=Path(f.filename).suffix.lower()
    if ext not in ['.cbz','.zip','.pdf','.epub']:raise Problem('仅支持 EPUB、CBZ、ZIP 和 PDF。')
    root=base(loc)
    i=uid();p=root/i;p.mkdir()
    try:
        if priv:vault.mark(p)
        rootdir=vault.Locker(p) if priv else p
        src=rootdir/('original'+ext)
        if priv:digest=src.put(f.stream)
        else:
            h=hashlib.sha256()
            with src.open('xb') as fd:
                while chunk:=f.stream.read(1024*1024):
                    h.update(chunk);fd.write(chunk)
            digest=h.hexdigest()
        if sql('select 1 from books join removed_works on id=member where digest=? and private=?',digest,int(priv)):
            raise Problem('此文件在「已删除作品」中，请在书架底部恢复。')
        if sql('select id from books where digest=?',digest):raise Problem('书库已有相同内容，已跳过。')
        if ext=='.epub':
            for old in sql('select exports from active_books where private=?',int(priv)):
                if any(e.get('digest')==digest for e in json.loads(old['exports'])):
                    raise Problem('这份 EPUB 已在原章节的成品中，可直接从章节菜单阅读。')
        pages=reader.info(src)[0]
        if not pages:raise Problem('文件中没有可用页面。')
        cover=reader.render(src,1)
        (rootdir/'blur.jpg').write_bytes(preview(cover,True).getvalue())
        if not priv:(p/'cover.jpg').write_bytes(preview(cover,False).getvalue())
        base(loc)
        title=check_name(title or Path(f.filename).stem)
        info=enrich.parse(src)
        if chapter_plan is not None:
            if not isinstance(chapter_plan,dict) or chapter_plan.get('digest')!=digest:
                raise Problem('文件已改变，请重新检测章节。')
            starts=chapter_plan.get('starts')
            if starts is not None:
                if (not isinstance(starts,list) or not starts or starts[0]!=1 or
                    any(type(x)!=int or x<1 or x>pages for x in starts) or starts!=sorted(set(starts))):
                    raise Problem('章节起始页需从 1 开始，按页码递增。')
                info['manualToc']=True
                info['toc']=[dict(page=x,title=f'第 {n} 话') for n,x in enumerate(starts,1)] if len(starts)>1 else []
        if ext=='.pdf':
            result=enrich.pdf_group(title,info.get('pdfTitle'))
            if grouping=='parts':
                result.update(volume=volume or '分段',part=ordinal,partName='')
            if grouping=='apart':result.update(series='',volume='',part=0,partName='')
            if grouping=='auto' and not series and result['series'] and info.get('author'):
                authors={json.loads(x['info']).get('author','').strip().casefold() for x in sql('select d.info from active_books b join descriptions d on b.id=d.id where b.series=? collate nocase and b.private=? and b.demo=0',result['series'],int(priv))}
                if authors-{''} and info['author'].strip().casefold() not in authors:
                    result.update(series='',conflict='同名作品作者不同，已单独保留')
            info.update(result)
            series='' if grouping=='apart' else series or result['series']
        else:
            series=series or info.get('series') or enrich.guess(title)
        match=None
        if ext in ('.zip','.cbz','.epub'):
            manifest=info['manifest']=enrich.page_manifest(src)
            chapter=enrich.chapter_id(title,info)
            options=sql('select b.*,d.info from active_books b left join descriptions d on b.id=d.id where b.demo=0 and b.private=? and b.pages=?',int(priv),pages) if manifest else []
            for o in options:
                other=Path(o['source']).suffix
                if other not in ('.zip','.cbz','.epub') or (ext=='.epub')==(other=='.epub'):continue
                if series and o['series'] and series.casefold()!=o['series'].casefold():continue
                old=json.loads(o['info'] or '{}')
                other_chapter=enrich.chapter_id(o['title'],old)
                if chapter and other_chapter and chapter!=other_chapter:continue
                if pages==1 and title.strip().casefold()!=o['title'].strip().casefold():continue
                if 'manifest' not in old:
                    try:old['manifest']=enrich.page_manifest(folder(o)/o['source'])
                    except Exception:continue
                    sql('insert or replace into descriptions values(?,?)',o['id'],json.dumps(old))
                if old['manifest']==manifest:
                    if match:  # Multiple possible matches require a manual choice.
                        match=None
                        break
                    match=o
        if match:series=match['series'] or series or match['title']
        sql('insert or replace into descriptions values(?,?)',i,json.dumps(info))
        sql('insert into books values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',i,title,series[:80],int(priv),loc['id'],src.name,pages,src.stat().st_size,0,'待制作','','[]',time.time(),digest)
        if match:pair_books(i,match['id'])
        return i
    except Exception:
        if ishere(loc):shutil.rmtree(p,ignore_errors=True)
        raise
@app.before_request
def protect():
    if request.host!=f'127.0.0.1:{port}':abort(403)
    if request.method=='POST' and (request.headers.get('X-Ink')!='inkshelf' or request.headers.get('Origin','http://'+request.host)!='http://'+request.host):abort(403)
    if not request.path.startswith('/'+key+'/'):abort(404)
@app.after_request
def headers(r):
    r.headers.update({'Cache-Control':'no-store, private','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; base-uri 'none'; frame-ancestors 'none'"})
    return r
@app.errorhandler(Problem)
def problem(e):return {'error':str(e)},409
@app.errorhandler(OSError)
def offline(e):return {'error':'读写失败。请检查空间、目录权限及网盘离线状态。'},409
@app.errorhandler(413)
def large(e):return {'error':'单次导入上限为 4 GB，请分批操作。'},413
def route(path,method='GET'):return app.route('/'+key+'/'+path,methods=[method])
@route('')
def main():
    saved=sql("select theme from appearance where id=1")
    mode=saved[0]['theme'] if saved else 'system'
    if mode not in ('light','dark','system'):mode='system'
    page=(ROOT/'shelf.html').read_text(encoding='utf-8')
    return page.replace('<html ',f'<html data-theme="{mode}" ',1)
@route('appearance','POST')
def appearance():
    theme=request.json.get('theme')
    if theme not in ('light','dark','system'):abort(400)
    sql('insert or replace into appearance values(1,?)',theme)
    return dict(theme=theme)
@route('shelf.css')
def css():return send_file(ROOT/'shelf.css')
@route('reader.js')
def readerjs():return send_file(ROOT/'reader.js')
@route('shelf.js')
def js():return send_file(ROOT/'shelf.js')
@route('works.js')
def worksjs():return send_file(ROOT/'works.js')
def vision_port(value):
    if type(value) is not int or not 1024<=value<=65535 or value==port:
        raise Problem('请选择本机模型服务的端口，范围 1024 到 65535。')
    return value

# Credentials stay in the app-specific macOS Keychain namespace.
_VISION_BASES={'local':'','openai':'https://api.openai.com/v1','deepseek':'https://api.deepseek.com'}
_approvals={}

def vision_base(provider,base):
    from urllib.parse import urlsplit
    if provider in _VISION_BASES:return _VISION_BASES[provider]
    if provider!='custom' or not isinstance(base,str):raise Problem('请选择识图服务。')
    if not base.strip():return ''
    value=base.strip().rstrip('/')
    try:
        url=urlsplit(value)
        if (len(value)>380 or not re.fullmatch(r'https://[A-Za-z0-9.-]+(?::[0-9]+)?(?:/[A-Za-z0-9._~-]+)*',value)
                or not re.fullmatch(r'(?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,}',url.hostname or '')
                or url.hostname.endswith(('.localhost','.local','.internal')) or url.port==0
                or any(x in ('.','..') for x in url.path.split('/')) or url.path.endswith('/chat/completions')):
            raise ValueError()
        return 'https://'+url.netloc.lower()+url.path
    except ValueError:raise Problem('请填服务的 HTTPS 基础地址，不含密钥、参数或 /chat/completions。')

def vision_host(value):
    import ipaddress
    if not isinstance(value,str):raise Problem('请填写模型服务的 IP 地址。')
    raw=value.strip().lower()
    if not raw or raw=='localhost':return '127.0.0.1'
    try:
        if '%' in raw:raise ValueError()
        ip=ipaddress.ip_address(raw)
        if ip.is_loopback:return str(ip)
        if ip.version==4:
            a,b=ip.packed[:2]
            if a==10 or (a==172 and 16<=b<=31) or (a,b)==(192,168):return str(ip)
        elif ip in ipaddress.ip_network('fc00::/7'):return str(ip)
    except ValueError:pass
    raise Problem('请填本机或局域网 IP，端口单独填写。公网服务请选第三方 HTTPS 接口。')

def vision_config(data):
    if not isinstance(data,dict) or type(data.get('enabled')) is not bool:raise Problem('请核对 AI 设置。')
    model=data.get('model','')
    if not isinstance(model,str) or len(model)>200 or (model and not model.isprintable()):raise Problem('请检查模型标识。')
    provider=data.get('provider','local')
    if not isinstance(provider,str):raise Problem('请核对服务商。')
    base=vision_base(provider,data.get('base',''))
    host=vision_host(data.get('host',''))
    port_number=vision_port(data.get('port',1234))
    if provider=='local' and host not in ('127.0.0.1','::1'):
        base='http://'+('['+host+']' if ':' in host else host)+':'+str(port_number)+'/v1'
    enabled=data['enabled'] and bool(model.strip())
    if enabled and provider!='local' and not base:raise Problem('请填写 HTTPS 基础地址。')
    managed=provider=='local' and host=='127.0.0.1' and port_number==1234 and (
        bool(model.strip()) and data.get('managed') is True)
    auto_unload=data.get('autoUnload',True)
    idle=data.get('unloadSeconds',180)
    if type(auto_unload) is not bool or type(idle) is not int or idle not in (0,60,180,300,600):
        raise Problem('请选择有效的本机模型卸载时间。')
    return dict(enabled=enabled,host=host,port=port_number,model=model.strip(),
                autoUnload=auto_unload,unloadSeconds=idle,managed=managed,
                autoSfw=data.get('autoSfw') is True,autoNsfw=data.get('autoNsfw') is True,
                manualAI=data.get('manualAI') is True,aiSfw=data.get('aiSfw') is True,aiNsfw=data.get('aiNsfw') is True,
                provider=provider,base=base,keySaved=provider!='local' and data.get('keySaved') is True)

def vision_preferences():
    try:return vision_config(json.loads((HOME/'vision.json').read_text()))
    except Exception:return vision_config(dict(enabled=False,model=''))

def credential(conf):
    service=kindle_mail.service.removesuffix('.QQ.SMTP')+'.Vision.'+conf['provider']
    return service,conf['base']

def vision_secret(conf):
    try:return kindle_mail.vault.get_password(*credential(conf))
    except Exception:raise Problem('无法从系统凭据存储读取 API 密钥。')

@route('vision-settings')
def vision_settings():
    return vision_preferences()

@route('vision-settings','POST')
def vision_save():
    if request.content_length is None or request.content_length>8192:abort(400)
    try:data=vision_config(request.json)
    except Problem:
        if not isinstance(request.json,dict) or request.json.get('enabled') is not False:raise
        data=vision_preferences()
        data.update(enabled=False,autoSfw=request.json.get('autoSfw') is True,autoNsfw=request.json.get('autoNsfw') is True)
        if request.json.get('apiKey') or request.json.get('forget'):raise
    secret=request.json.get('apiKey','')
    if not isinstance(secret,str) or len(secret)>2048 or (secret and not re.fullmatch('[!-~]+',secret)):raise Problem('请检查 API 密钥格式。')
    with changes:
        old=vision_preferences()
        # Other providers cannot overwrite the local lifecycle preferences.
        if not data['managed']:
            for k in ('autoUnload','unloadSeconds'):data[k]=old[k]
        data['keySaved']=False
        if data['provider']!='local' and data['base']:
            ident=credential(data)
            forget=request.json.get('forget') is True
            same=ident==credential(old) and old['keySaved']
            try:
                if forget:
                    if vision_secret(data):kindle_mail.vault.delete_password(*ident)
                    data['enabled']=False
                elif secret:
                    kindle_mail.vault.set_password(*ident,secret)
                    data['keySaved']=True
                elif data['enabled']:
                    data['keySaved']=bool(vision_secret(data))
                elif same:data['keySaved']=True
            except Exception:raise Problem('请允许墨架访问系统凭据存储，再次保存。')
            if data['enabled'] and not data['keySaved']:raise Problem('请填写该服务的 API 密钥。')
        with tempfile.NamedTemporaryFile('w',dir=HOME,delete=False) as f:
            json.dump(data,f)
        try:os.replace(f.name,HOME/'vision.json')
        finally:Path(f.name).unlink(missing_ok=True)
        _approvals.clear()
    return data

def vision_target(conf):
    return {k:conf[k] for k in ('provider','base','model')}

@route('vision-consent/<i>','POST')
def vision_consent(i):
    with changes:
        b=access(i);conf=vision_preferences()
        if (b['demo'] or not b['private'] or not conf['enabled'] or not conf['base']
                or request.json.get('target')!=vision_target(conf)):abort(403)
        now=time.monotonic()
        for token,entry in list(_approvals.items()):
            if entry[0]<=now or entry[1]==i:_approvals.pop(token)
        ticket=secrets.token_urlsafe(24)
        _approvals[ticket]=(now+120,i,request.args.get('token'),conf)
        return dict(ticket=ticket)

def remote_title(image,conf,secret,validate):
    import base64,cover_vlm,requests
    from title_language import simplify,chinese_title
    page=image.convert('RGB')
    page.thumbnail((1600,2300))
    buf=io.BytesIO()
    page.save(buf,'JPEG',quality=89)
    content=[dict(type='text',text=cover_vlm.PROMPT1),
             dict(type='image_url',image_url=dict(url='data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode('ascii')))]
    payload=dict(model=conf['model'],messages=[dict(role='user',content=content)])
    if conf['provider']=='openai':payload.update(store=False,max_completion_tokens=1500)
    if conf['provider']=='deepseek' and conf['model']=='deepseek-flash':payload['thinking']=dict(type='disabled')
    with requests.Session() as session:
        session.trust_env=False
        validate()
        response=session.post(conf['base']+'/chat/completions',json=payload,headers={'Authorization':'Bearer '+secret} if secret else {},
                              timeout=(8,75),allow_redirects=False)
        if response.status_code!=200:
            raise Problem({401:'API 密钥无效。',403:'请检查模型访问权限。',429:'调用受限，请检查额度或稍后重试。'}.get(
                response.status_code,'服务未接受请求，请检查地址、模型和图片输入支持。'))
        item=cover_vlm.extract_json(response.json()['choices'][0]['message']['content']) or {}
    title=simplify(item.get('title',''))
    original=item.get('original_title','')
    if (item.get('certainty')!='clear' or not 2<=len(title)<=70 or not chinese_title(title)
            or len(cover_vlm.norm(original))<2 or len(cover_vlm.norm(title))<2 or re.fullmatch(r'(?:r[ -]?18\+?|18\+|adult only|original book|jmcomic|sample|preview|\d+)',title,re.I)):
        raise Problem('没有得到清晰的简体中文书名。')
    return dict(name=check_name(title),original=original[:100])

@route('vision-models','POST')
def vision_models():
    import cover_vlm
    if not isinstance(request.json,dict):abort(400)
    selected=vision_port(request.json.get('port'))
    host=vision_host(request.json.get('host',''))
    local=host=='127.0.0.1' and selected==1234
    disk=[]
    if local:
        try:disk=cover_vlm.disk_list()
        except Exception:pass
    try:
        with cover_vlm.session() as s:
            models=cover_vlm.models(s,selected,host)
    except Exception:
        if not disk:raise Problem('无法读取模型列表。请检查模型是否已下载、服务 IP 和端口。')
        models=[]
    if not local:return dict(models=models)
    # Do not offer an already loaded alias as a different model that would fail after its TTL.
    known={x[k] for x in disk for k in ('modelKey','id','alias') if x.get(k)}
    return dict(models=[m for m in models if m not in known and not m.startswith(cover_vlm.JOB_PREFIX)],installed=disk)

@route('catalogue','POST')
def catalogue():
    query=check_name(request.json.get('query'))[:80]
    try:return dict(items=enrich.catalogue(query,request.json.get('private') is True))
    except Exception:raise Problem('暂时无法连接 Bangumi，请检查网络或稍后重试。已有资料未更改。')

@route('first-title/<i>','POST')
def first_title(i):
    import cover_vlm
    b=access(i)
    if b['demo'] or request.json.get('unmatched') is not True or request.json.get('fallback') is not True:abort(400)
    conf=vision_preferences()
    if not conf['enabled']:raise Problem('AI 未启用，仍可联网查询或手动编辑。')
    remote=bool(conf['base'])
    if remote:
        if request.json.get('target')!=vision_target(conf):abort(403)
        if b['private']:
            with changes:
                ticket=request.json.get('consent')
                entry=_approvals.pop(ticket,None) if isinstance(ticket,str) else None
                if not entry or entry[0]<=time.monotonic() or entry[1:]!=(i,request.args.get('token'),conf):abort(403)
        secret=None
        if conf['provider']!='local':
            secret=vision_secret(conf)
            if not secret:raise Problem('请先在资料检索设置中保存 API 密钥。')
    src=folder(b)/b['source']
    if not src.is_file() or src.is_symlink():raise Problem('无法读取选中章节的第一页。')
    def validate():
        current=book(i)
        if (not allowed(current) or current['private']!=b['private'] or current['source']!=b['source']
                or conf!=vision_preferences()):raise Problem('书架或服务设置已变化，请重新查询。')
    try:
        page=reader.render(src,1)
        if remote:
            suggestion=remote_title(page,conf,secret,validate)
            validate()
            return suggestion
        result=cover_vlm.recognize(page,port=conf['port'],model=conf['model'],host=conf['host'],
                                   unload_seconds=conf['unloadSeconds'] if conf['autoUnload'] else None,managed=conf['managed'])
    except Problem:raise
    except Exception:raise Problem('无法连接识图服务或读取结果，请检查服务设置。' if remote else '本地 AI 无法读取第一页，已保留原书名。')
    validate()
    if not result.get('verified'):
        raise Problem((result.get('reason') or '无法确认第一页标题，已保留原书名。')+result.get('warning',''))
    item=dict(name=check_name(result['title'])[:80],original=result.get('original_title','')[:100])
    if result.get('warning'):item['warning']=result['warning']
    return item

@route('describe/<i>','POST')
def describe(i):
    with changes:
        b=book(i);d=request.json
        group=[x for x in sql('select * from active_books where private=? and demo=?',b['private'],b['demo']) if x['series'].strip().casefold()==b['series'].strip().casefold()] if b['series'] else [b]
        if sorted(d.get('ids',[]))!=sorted(x['id'] for x in group) or d.get('cover') not in d.get('ids',[]):raise Problem('章节已变化，请刷新后重试。')
        new=check_name(d['name'])[:80]
        with connect() as c:
            for x in group:
                old=c.execute('select info from descriptions where id=?',(x['id'],)).fetchone()
                info=json.loads(old[0]) if old else {}
                info.update(author=str(d.get('author','')).strip()[:100],summary=str(d.get('summary','')).strip()[:1200],front=x['id']==d['cover'])
                c.execute('insert or replace into descriptions values(?,?)',(x['id'],json.dumps(info)))
                c.execute('update books set series=? where id=?',(new,x['id']))
    return dict(ok=True)
def pair_books(i,target):
    original=book(i)
    with connect() as c:
        if not target:
            c.execute('delete from variants where member=?',(i,))
            return
        other=book(target)
        if i==target or original['private']!=other['private'] or original['demo'] or other['demo']:abort(400)
        group=c.execute('select groupid from variants where member=?',(target,)).fetchone()
        marker=group[0] if group else uid()
        series=other['series'] or other['title']
        for member in [i,target]:
            c.execute('insert or replace into variants values(?,?)',(member,marker))
            c.execute('update books set series=? where id=?',(series,member))
@route('pair/<i>','POST')
def pair(i):
    with changes:pair_books(i,request.json.get('target'))
    return dict(ok=True)
def shared_toc(b,meta):
    # Only share boundaries for identical page streams, never for a manual pairing alone.
    chosen=meta
    if meta.get('manifest'):
        peers=sql("""select d.info from variants v join variants w on v.groupid=w.groupid
            join active_books p on p.id=w.member join descriptions d on d.id=p.id
            where v.member=? and p.pages=? and p.private=? order by p.created desc,p.id""",
            b['id'],b['pages'],b['private'])
        info=[json.loads(x['info']) for x in peers]
        peers=[x for x in info if x.get('manifest')==meta['manifest']]
        if peers:
            chosen=max(peers,key=lambda m:(bool(m.get('manualToc')),len(enrich.chapters(m,b['pages'])) if not m.get('manualToc') else 0))
    toc=enrich.chapters(chosen,b['pages'])
    labels=meta.get('chapterLabels',{})
    for entry in toc:
        entry['title']=labels.get(str(entry['page']),entry['title'])
    return toc

@route('chapter-title/<i>','POST')
def chapter_title(i):
    with changes:
        b=access(i);d=request.json
        start,end=d.get('start'),d.get('end')
        if type(start)!=int or type(end)!=int:abort(400)
        bounds=chapter_bounds(b)
        if (start,end) not in bounds or (start,end) in hidden_ranges(i):raise Problem('章节已变化，请重新打开目录。')
        name=check_name(d.get('title'))
        members=sql('''select b.* from active_books b join variants v on b.id=v.member
            where v.groupid=(select groupid from variants where member=?) and b.private=? and b.series=? collate nocase''',i,b['private'],b['series']) or [b]
        with connect() as c:
            for x in members:
                if x['pages']!=b['pages'] or (start,end) not in chapter_bounds(x):continue
                row=c.execute('select info from descriptions where id=?',(x['id'],)).fetchone()
                meta=json.loads(row[0]) if row else {}
                meta.setdefault('chapterLabels',{})[str(start)]=name
                c.execute('insert or replace into descriptions values(?,?)',(x['id'],json.dumps(meta)))
    return dict(ok=True)

# Recheck changed files, including equal-sized replacements. Never cache file contents.
from functools import lru_cache
def file_stamp(asset):
    path=asset.file if isinstance(asset,vault.Asset) else asset
    if path.is_symlink() or not path.is_file():raise OSError()
    st=path.stat()
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)

@lru_cache(maxsize=4096)
def file_hash(asset,stamp):
    with asset.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
    if file_stamp(asset)!=stamp:raise OSError()
    return digest

def verified(asset,digest):
    try:return bool(digest) and file_hash(asset,file_stamp(asset))==digest
    except Exception:return False

@lru_cache(maxsize=16384)
def checked_page(asset,stamp):
    with asset.open('rb') as stream:
        data=stream.read()
    with Image.open(io.BytesIO(data)) as im:
        if im.format!='PNG':return False
        im.verify()
    return file_stamp(asset)==stamp

def page_cached(store,n,method):
    try:
        asset=store.asset(n,method)
        return checked_page(asset,file_stamp(asset))
    except Exception:return False

@route('chapter-sr','POST')
def chapter_sr():
    # Only scan the currently displayed batch, on demand, outside shelf refresh.
    entries=request.json.get('chapters')
    if not isinstance(entries,list) or len(entries)>50:abort(400)
    sources={};result=[]
    for entry in entries:
        i,a,z=entry['id'],entry['start'],entry['end']
        if i not in sources:
            b=book(i)
            if bool(b['private'])!=(request.json.get('mode')=='nsfw'):abort(403)
            try:
                src=folder(b)/b['source']
                store=sr_store.Store(src)
                sources[i]=(store if store.dir.is_dir() and store.valid() else None,set(chapter_bounds(b)))
            except (OSError,Problem):sources[i]=(None,set())
        store,bounds=sources[i]
        if not store or (a,z) not in bounds:
            result.append(0);continue
        count=0
        for n in range(a,z+1):
            for method in store.available(n):
                if page_cached(store,n,method):
                    count+=1;break
        result.append(count if store.valid() else 0)
    return dict(counts=result)

def hidden_ranges(i):
    return {(r['a'],r['z']) for r in sql('select a,z from hidden_chapters where member=?',i)}

@route('chapter-visibility/<i>','POST')
def chapter_visibility(i):
    with changes:
        b=access(i);d=request.json
        a,z,hide=d.get('start'),d.get('end'),d.get('hide')
        if type(a)!=int or type(z)!=int or type(hide)!=bool:abort(400)
        members=sql("""select b.* from active_books b join variants v on v.member=b.id
            where v.groupid=(select groupid from variants where member=?) and b.private=? and b.series=? collate nocase""",i,b['private'],b['series']) or [b]
        if sorted(x['id'] for x in members)!=sorted(d.get('members',[])):
            raise Problem('文件版本已变化，请刷新后重试。')
        for x in members:
            if x['status'] in ('排队中','制作中') or any(x['id'] in j['ids'] and j['status'] in ink_jobs.active for j in print_queue.jobs()) or _sr_state['active']:raise Problem('请等待处理结束后再试。')
            if (a,z) not in chapter_bounds(x):raise Problem('各版本的章节范围不一致，请先解除关联。')
        with connect() as c:
            for x in members:
                cmd='insert or ignore into hidden_chapters values(?,?,?)' if hide else 'delete from hidden_chapters where member=? and a=? and z=?'
                c.execute(cmd,(x['id'],a,z))
    return dict(ok=True)

@route('remove-output/<i>','POST')
def remove_output(i):
    with changes:
        b=access(i);d=request.json;name=d.get('name')
        if not isinstance(name,str) or Path(name).name!=name or not name.lower().endswith('.epub') or name.casefold()==b['source'].casefold():abort(400)
        records=json.loads(b['exports'])
        matches=[f for f in records if f['name'].casefold()==name.casefold()]
        if len(matches)!=1:raise Problem('成品已变化，请刷新后再试。')
        f=matches[0]
        if (f not in visible_exports(b) or f['name']!=name or not f.get('master',True)
            or not f.get('digest') or f['digest']!=d.get('digest') or f.get('selection',[])!=d.get('selection',[])
            or f.get('members',[])!=d.get('members',[])):
            raise Problem('成品或包含的章节已变化，请重新确认。')
        ids=set(f.get('members',[]))|{i}
        if _sr_state['active'] or any(book(j)['status'] in ('制作中','排队中') or any(j in a['ids'] and a['status'] in ink_jobs.active for a in print_queue.jobs()) for j in ids):
            raise Problem('请等待处理结束后再删除成品。')
        asset=output_asset(b,f)
        path=asset.file if isinstance(asset,vault.Asset) else asset
        if path.parent.is_symlink() or not verified(asset,f['digest']):raise Problem('成品缺失或内容有变化，已停止删除。')
        # Only stage the exact validated master. Restore it if saving the encrypted index fails.
        temp=path.with_name('.ink-remove-'+uid())
        stamp=file_stamp(asset)
        path.rename(temp)
        try:
            if file_stamp(temp)[:4]!=stamp[:4]:raise Problem('文件已变化，请刷新后再试。')
            records.remove(f)
            with connect() as c:
                c.execute('update books set exports=?,progress=? where id=?',(json.dumps(records),'',i))
                for table in ('positions','offsets','reading_modes'):
                    c.execute('delete from '+table+' where key=?',(i+':'+name,))
        except BaseException:
            temp.rename(path);raise
        for code,entry in list(reading.items()):
            if entry[1]==i+':'+name:reading.pop(code,None)
        try:temp.unlink()
        except OSError:return dict(ok=True,warning='已移除成品记录，磁盘暂存文件未能清理。')
    return dict(ok=True)

def work_key(b):
    if not b['series']:return ('file',b['id'])
    return ('series',unicodedata.normalize('NFKC',b['series']).lower().strip())

def removed_list(private,demos):
    removed={}
    for b in sql("""select r.batch,b.title,b.series,b.demo from removed_works r join books b on b.id=r.member
                    where b.private=? and b.demo<=? order by r.removed desc""",private,demos):
        item=removed.setdefault(b['batch'],dict(batch=b['batch'],title=b['series'] or b['title'],demo=b['demo'],count=0))
        item['count']+=1
    return list(removed.values())

@route('remove-work/<i>','POST')
def remove_work(i):
    with changes:
        b=access(i)
        group=[x for x in sql('select * from active_books where private=? and demo=?',b['private'],b['demo']) if work_key(x)==work_key(b)]
        ids={x['id'] for x in group}
        requested=request.json.get('members')
        if not isinstance(requested,list) or sorted(ids)!=sorted(requested):
            raise Problem('作品内容已变化，请刷新后重新确认。')
        if _sr_state['active'] or any(x['status'] in ('排队中','制作中') or any(x['id'] in j['ids'] and j['status'] in ink_jobs.active for j in print_queue.jobs()) for x in group):
            raise Problem('请等待制作、发送或超分完成。')
        batch=uid();stamp=time.time()
        with connect() as c:
            c.executemany('insert into removed_works values(?,?,?)',[(j,batch,stamp) for j in ids])
        for j in ids:
            unlocked.pop(j,None);cover_keys.pop(j,None);cover_expiry.pop(j,None)
        for code,entry in list(reading.items()):
            if entry[1].split(':',1)[0] in ids:reading.pop(code,None)
    return dict(ok=True)

@route('restore-work','POST')
def restore_work():
    with changes:
        data=request.json
        if data.get('mode') not in ('sfw','nsfw'):abort(400)
        batch=data.get('batch')
        rows=sql('select b.* from books b join removed_works r on r.member=b.id where r.batch=?',batch)
        if not rows or any(b['private']!=int(data['mode']=='nsfw') for b in rows):abort(404)
        b=rows[0]
        if b['series'] and any(work_key(x)==work_key(b) for x in sql('select * from active_books where private=? and demo=?',b['private'],b['demo'])):
            if data.get('merge') is not True:return dict(merge=True)
        sql('delete from removed_works where batch=?',batch)
        return dict(ok=True)

@route('books')
def books():
    demos=first('select demos from prefs')['demos']
    private=int(request.args.get('mode')=='nsfw')
    rows=sql('select id,title,series,private,loc,pages,bytes,demo,status,progress,exports,source from active_books where private=? and demo<=? order by created desc',private,demos)
    allmeta={m['id']:json.loads(m['info']) for m in sql('select * from descriptions')}
    positions={m['key']:m for m in sql('select key,page,stamp from positions')}
    variants={m['member']:m['groupid'] for m in sql('select * from variants')}
    private_map={x['id']:x['private'] for x in sql('select id,private from active_books')}
    jobs={x['id']:x['stamp'] for x in sql('select * from last_jobs')}
    address=recipient().get('address')
    sent={};hidden={}
    for h in sql('select * from hidden_chapters'):hidden.setdefault(h['member'],[]).append([h['a'],h['z']])
    if address:
        for h in sql('select * from submissions where recipient_key=?',destination_key(address)):
            if private_map.get(h['member'])==private:
                sent.setdefault(h['member'],[]).append([h['first_page'],h['last_page'],h['stamp'],h['partial']])
    paused_books=print_queue.paused_books(private) if any(r['status']=='制作中' for r in rows) else {}
    for r in rows:
        if r['id'] in paused_books:r['progress']=paused_books[r['id']]
        r['sealed']=bool(r['private'] and not r['demo'])
        if not r['demo'] and not r['private']:
            r['sealed']=bool(sql('select id from protected_ids where id=?',r['id']))
        r['jobTime']=jobs.get(r['id'],0)
        r['hiddenRanges']=hidden.get(r['id'],[])
        r['sentRanges']=sent.get(r['id'],[])
        try:
            directory=folder(r) if r['demo'] else book_directory(r)
            source=vault.Asset(directory,r['source']) if r['sealed'] else directory/r['source']
            r['sourceOK']=source.is_file() and not source.is_symlink() and source.stat().st_size==r['bytes']
        except Exception:r['sourceOK']=False
        r['variant']=variants.get(r['id'],r['id'])
        r['info']=allmeta.get(r['id'],{})
        r['info'].pop('fingerprints',None)
        r['info']['toc']=shared_toc(r,r['info'])
        r['info'].pop('manifest',None)
        if r['demo']:
            r['info'].setdefault('summary',enrich.samples.get(r['id'],''))
            r['info'].setdefault('author','墨架试读集')
        r['exports']=visible_exports(r,private_map)
        for record in r['exports']:
            try:
                directory=dest(r) if r['demo'] else book_directory(r)
                path=vault.Asset(directory,record['name']) if r['sealed'] or record.get('sealed') else directory/record['name']
                record['available']=path.is_file() and not path.is_symlink() and path.stat().st_size==record['size'] and verified(path,record.get('digest'))
            except Exception:
                record['available']=False
        r['format']=Path(r.pop('source')).suffix[1:].upper()
        pos=positions.get(r['id'],{})
        r['read']=pos.get('page',0)
        r['stamp']=pos.get('stamp',0)
    locs=sql('select * from locations order by rowid')
    for x in locs:x['online']=ishere(x)
    opts=vision_preferences()
    preference=sql('select version from reader_preference where id=1')
    version=preference[0]['version'] if preference else 'made'
    # Project a finished volume's last position into the series without overwriting the original bookmark.
    if version=='made':
        byid={b['id']:b for b in rows}
        for owner in rows:
            for f in owner['exports']:
                if not f['available']:continue
                pos=positions.get(owner['id']+':'+f['name'])
                if not pos or not f.get('master',True) or re.search(r'-(?:网传|邮件)(?:-第\d+册|Q\d+)\.epub$',f['name']):continue
                ranges=f.get('selection')
                if not ranges and len(f.get('members',[]))<=1 and f.get('chapters',1)==1 and not owner['info']['toc']:
                    ranges=[[owner['id'],1,owner['pages'],1,f['pages']]]
                for i,a,z,u,v in ranges or []:
                    b=byid.get(i)
                    if b and u<=pos['page']<=v and pos['stamp']>b['stamp']:
                        b.update(stamp=pos['stamp'],read=a+round((pos['page']-u)*(z-a)/max(1,v-u)))
    return dict(books=rows,removed=removed_list(private,demos),defaults=workflow_defaults(),readerVersion=version,locations=locs,demos=demos,manualAI=opts['manualAI'],visionEnabled=opts['enabled'],visionProvider=opts['provider'],visionBase=opts['base'],autoAI=dict(sfw=opts['aiSfw'],nsfw=opts['aiNsfw']),autoQueries=dict(sfw=opts['autoSfw'],nsfw=opts['autoNsfw']))
WORKFLOW_DEFAULTS=dict(strategy='compress',model='anime',edition='A',mode='rtl',pair='auto',layout='auto',target='web',quality=95,
                       trim=True,fill=True,sideways=True,review=False,autoTone=True,tuning=[0,0,0,0],sr='anime',srTone='follow',direction='auto',spread='single')
def workflow_defaults():
    row=sql('select prefs from workflow where id=1')
    stored=json.loads(row[0]['prefs']) if row else {}
    if 'strategy' not in stored and stored.get('target')=='mail':stored['strategy']='split'
    if not stored:return dict(WORKFLOW_DEFAULTS,edition='C',tuning=[3,3,5,4])
    if stored.get('edition')=='C' and 'tuning' not in stored:stored.update(model='off',autoTone=False)
    return {**WORKFLOW_DEFAULTS,**stored}

@route('workflow','POST')
def set_workflow():
    data=request.json
    if not isinstance(data,dict):abort(400)
    version=data.get('version')
    if version not in ('made','original'):abort(400)
    opts={k:data.get(k,v) for k,v in WORKFLOW_DEFAULTS.items()}
    build_options(opts)
    if (opts['direction'] not in ('auto','ltr','rtl','scroll','vertical') or opts['spread'] not in ('single','double')
        or opts['srTone'] not in ('follow',*sr_store.TONES) or opts['sr'] not in sr_store.METHODS or any(type(opts[k]) is not bool for k in ('trim','fill','sideways','review','autoTone'))):abort(400)
    with connect() as c:
        c.execute('insert or replace into reader_preference values(1,?)',(version,))
        c.execute('insert or replace into workflow values(1,?)',(json.dumps(opts),))
    return dict(defaults=opts,readerVersion=version)

@route('reader-version','POST')
def reader_version():
    value=request.json.get('version')
    if value not in ('made','original'):abort(400)
    sql('insert or replace into reader_preference values(1,?)',value)
    return dict(ok=True)

@route('prefs','POST')
def prefs():
    sql('update prefs set demos=?',int(request.json.get('demos') is True));return dict(ok=True)
@route('location','POST')
def choose():
    with changes:
        if request.json.get('path'):
            p=Path(request.json['path'])
            if not p.is_absolute() or not p.is_dir():raise Problem('请选择已连接的文件夹。')
            i=save_root(p)
        else:i=request.json['id']
        base(location(i))
        sql('update locations set active=(id=?)',i)
        return dict(ok=True)
@route('pdf-names','POST')
def pdf_names():
    return dict(rows=[enrich.pdf_group(Path(n).stem) for n in request.json['names']])

@route('import-scan','POST')
def scan_import():
    rows=[]
    for f in request.files.getlist('books'):
        ext=Path(f.filename).suffix.lower()
        if ext not in ('.pdf','.epub','.zip','.cbz'):abort(400)
        try:
            with tempfile.TemporaryDirectory(dir=sessionpath,prefix='ink-scan-') as tmp:
                src=vault.Asset(Path(tmp),'scan'+ext)
                digest=src.put(f.stream)
                count=reader.info(src)[0]
                if not count:raise ValueError()
                if ext=='.cbz':
                    with vault.archive(src) as archive:
                        if archive.comment==b'InkShelf-Pages-1':
                            for number,entry in enumerate(engine.image_entries(archive),1):
                                try:
                                    if entry.file_size>256*1024**2:raise ValueError()
                                    with archive.open(entry) as stream,Image.open(stream) as page:
                                        if min(page.size)<16 or page.width*page.height>60000000:raise ValueError()
                                        page.load()
                                except Exception:
                                    raise Problem(f'第 {number} 张图片损坏或尺寸不支持，请检查后重新选择。')
                toc=enrich.chapters(enrich.parse(src),count)
                rows.append(dict(pages=count,starts=[e['page'] for e in toc] or [1],digest=digest))
        except Problem as e:rows.append(dict(error=str(e)))
        except Exception:rows.append(dict(error='读取失败，请检查文件格式和磁盘空间。'))
    return dict(rows=rows)

@route('import','POST')
def upload():
    files=request.files.getlist('books')
    if not files or request.form.get('mode') not in ('sfw','nsfw'):abort(400)
    try:plans=json.loads(request.form['chapterPlans']) if 'chapterPlans' in request.form else [None]*len(files)
    except ValueError:abort(400)
    if not isinstance(plans,list) or len(plans)!=len(files):abort(400)
    ids=[];failed=[]
    with changes:
        loc=active()
        if loc['id']!=request.form.get('loc'):raise Problem('存储位置已改变，请重新确认。')
        base(loc)
        grouping=request.form.get('pdfMode','auto')
        series=request.form.get('series','').strip()
        if grouping=='parts' and not series:raise Problem('请先填写这几份 PDF 所属的作品名。')
        for ordinal,f in enumerate(files,1):
            try:ids.append(insert(f,loc,request.form['mode']=='nsfw',request.form.get('title','') if len(files)==1 else '',series,grouping,request.form.get('volume','').strip()[:40],ordinal,plans[ordinal-1]))
            except Problem as e:failed.append(f.filename+' · '+str(e))
            except Exception:failed.append(f.filename+' · 读取失败，请检查文件格式、磁盘空间及网盘连接。')
        if ids and request.form.get('attach'):
            sql("update books set series=? where id=? and private=? and demo=0 and series=''",request.form.get('series','').strip()[:80],request.form['attach'],int(request.form['mode']=='nsfw'))
    paired=sum(bool(sql('select 1 from variants where member=?',i)) for i in ids)
    notices=[]
    for row in sql('select b.id,b.title,d.info from active_books b join descriptions d on d.id=b.id where b.private=? and d.info like ?',int(request.form['mode']=='nsfw'),'%"conflict"%'):
        if row['id'] in ids and json.loads(row['info']).get('conflict'):notices.append(row['title']+' · '+json.loads(row['info'])['conflict'])
    return dict(ids=ids,failed=failed,paired=paired,notices=notices)
@route('unlock/<i>','POST')
def unlock(i):
    book(i);token=secrets.token_hex(20);unlocked[i]=token
    return dict(token=token)
@route('show-cover/<i>','POST')
def show_cover(i):
    if not book(i)['private']:abort(400)
    token=secrets.token_hex(20);cover_keys[i]=token;cover_expiry[i]=time.monotonic()+COVER_SECONDS
    return dict(token=token,seconds=COVER_SECONDS)
@route('lock','POST')
def lock():
    for i,value in request.json.items():
        if unlocked.get(i)==value:unlocked.pop(i,None)
        if cover_keys.get(i)==value:cover_keys.pop(i,None);cover_expiry.pop(i,None)
    return dict(ok=True)
def allowed(b):return not b['private'] or (unlocked.get(b['id']) and request.args.get('token')==unlocked[b['id']])
def access(i):
    b=book(i)
    if not allowed(b):abort(403)
    return b
@route('cover/<i>')
def cover(i):
    b=book(i);name='cover.jpg' if allowed(b) or (cover_expiry.get(i,0)>time.monotonic() and cover_keys.get(i) and request.args.get('cover')==cover_keys[i]) else 'blur.jpg'
    f=folder(b)/name
    if name=='cover.jpg' and not f.is_file():
        return send_file(preview(reader.render(folder(b)/b['source'],1),False),mimetype='image/jpeg',conditional=False)
    if isinstance(f,vault.Asset):return send_file(io.BytesIO(f.read_bytes()),mimetype='image/jpeg',conditional=False)
    return send_file(f,conditional=False)
@route('page/<i>/<int:n>')
def page(i,n):
    b=access(i)
    if not 1<=n<=b['pages']:abort(404)
    src=folder(b)/b['source']
    return send_file(reader.jpeg(src,n),mimetype='image/jpeg')
reading={}
def spread_flags(z):
    spreads=[];turned=[]
    if 'book.opf' in z.namelist() and z.getinfo('book.opf').file_size<4000000:
        for tag,number in re.findall(rb'<itemref id="ink-(wide|turned)-(\d{1,7})"',z.read('book.opf')):
            spreads.append(int(number))
            if tag==b'turned':turned.append(int(number))
    return spreads,turned

def open_read(src,title,identity,private=None):
    if not src.is_file():raise Problem('未找到原稿，请检查存储位置。')
    try:count,_,rtl=reader.info(src)
    except Exception:raise Problem('无法打开这本书。请确认文件完整、可离线读取且未加密。')
    code=uid()
    if len(reading)>3:reading.pop(next(iter(reading)),None)
    reading[code]=(src,identity,private,count,unlocked.get(private))
    prev=sql('select * from positions where key=?',identity)
    prefs=sql('select opts from view_settings where id=1')
    settings=json.loads(prefs[0]['opts']) if prefs else {}
    # The older reader saved its layout globally. Never inherit it across unrelated books.
    settings.pop('layout',None);settings.pop('direction',None)
    owner=sql('select series,demo,private from books where id=?',identity.split(':',1)[0])
    series=owner[0]['series'] if owner else ''
    if series:
        style=sql('''select m.direction,m.layout from reading_modes m join books b on b.id=substr(m.key,1,instr(m.key||':',':')-1)
            where b.private=? and b.demo=? and b.series=? collate nocase order by m.stamp desc limit 1''',
            owner[0]['private'],owner[0]['demo'],series)
    else:style=sql('select direction,layout from reading_modes where key=?',identity)
    if style:settings.update(style[0])
    else:
        defaults=workflow_defaults()
        if defaults['direction']!='auto' or defaults['spread']!='single':
            settings.update(direction=defaults['direction'],layout=defaults['spread'])
    detected=enrich.reading_style(src,series+' '+title)
    offset=sql('select frac from offsets where key=?',identity)
    spreads=[];turned=[]
    if src.suffix.lower()=='.epub':
        try:
            with vault.archive(src) as z:spreads,turned=spread_flags(z)
        except (OSError,ValueError,KeyError):pass
    return dict(spreads=spreads,turned=turned,id=code,title=title,stamp=prev[0]['stamp'] if prev else 0,frac=offset[0]['frac'] if offset else 0,toc=enrich.parse(src).get('toc',[]),pages=count,rtl=rtl,kind=src.suffix[1:].upper(),
                page=min(count,prev[0]['page']) if prev else 1,settings=settings,detected=detected)
@route('local','POST')
def local_file():
    src=Path(request.json['path'])
    if not src.is_absolute() or src.suffix.lower() not in ('.epub','.pdf','.cbz','.zip'):abort(400)
    return open_read(src,src.stem,hashlib.sha256(os.fsencode(src)).hexdigest())
@route('read/<i>','POST')
def start_reader(i):
    b=access(i);name=request.json.get('output')
    if name:
        record=next((f for f in visible_exports(b) if f['name']==name),None)
        if not record:abort(404)
        src=output_asset(b,record)
    else:src=folder(b)/b['source']
    if src.is_symlink():abort(404)
    result=open_read(src,b['title'],i+(':'+name if name else ''),i if b['private'] else None)
    if name and record.get('spreads') is not None:result.update(spreads=record['spreads'],turned=record.get('turned',[]))
    return result
def session(code,closing=False):
    entry=reading.get(code)
    if not entry:abort(404)
    src,identity,secret,count,grant=entry
    # Final progress can arrive just after the shelf locks. Never reopen pages on a new grant.
    if secret and not closing and (not grant or grant!=unlocked.get(secret)):abort(403)
    return src,identity,count
def default_tone():
    prefs=workflow_defaults()
    tone=prefs['srTone']
    if tone=='follow':tone=prefs['edition']
    return tone if tone in sr_store.TONES else 'color'

def requested_tone():
    tone=request.args.get('tone')
    if tone is not None and tone not in sr_store.TONES:abort(400)
    return tone

@route('leaf/<code>/<int:n>')
def leaf(code,n):
    src,identity,count=session(code)
    if not 1<=n<=count:abort(404)
    if request.args.get('thumb')=='1':
        im=reader.render(src,n);im.thumbnail((180,230));return send_file(preview(im,False),mimetype='image/jpeg')
    if request.args.get('stored')=='1':
        try:
            data=sr_store.Store(src).for_reader(n,requested_tone(),default_tone())
            session(code)
            if data:return send_file(io.BytesIO(data),mimetype='image/png')
        except OSError:pass
    return send_file(reader.jpeg(src,n),mimetype='image/jpeg')
@route('enhance/<code>/<int:n>/<method>')
def enhance(code,n,method):
    src,identity,count=session(code)
    if method not in ('anime','fast','balanced') or not 1<=n<=count:abort(404)
    override=requested_tone()
    try:
        store=sr_store.Store(src)
        data,state=sr_page(store,n,method)
        # Legacy live readers without a tone query expect the colour master.
        tone=override or store.tone(n,method) or (default_tone() if request.args.get('auto')=='1' else 'color')
        data=sr_store.display(data,tone)
    except Exception:return {'error':'超分暂不可用'},503
    session(code)
    if not data:return '',204
    resp=send_file(io.BytesIO(data),mimetype='image/png')
    resp.headers['X-Ink-Cache']=state
    return resp
# A single local batch may run alongside reading. Release the GPU between pages.
_sr_lock=threading.RLock()
_sr_state=dict(active=False)
_sr_cancel=threading.Event()

def sr_page(store,n,method,batch=False):
    with enrich.gpu:
        data=store.read(n,method,prefer=True) if page_cached(store,n,method) else None
        if data:return data,'hit'
        if not store.valid():raise OSError()
        data=enrich.upscale(store.src,store.version,n,method,sessionpath)
        if data is None:return None,'large'
        if not store.valid():raise OSError()
        try:store.save(n,method,data)
        except (BufferError,OSError):
            if batch:raise
            return data,'memory'
        return data,'saved'

def sr_plan(d):
    method=d.get('method')
    if method not in sr_store.METHODS:abort(400)
    portions=[]
    if 'session' in d:
        src,_,count=session(d['session'])
        first,last=d.get('first'),d.get('last')
        if type(first)!=int or type(last)!=int or not 1<=first<=last<=count:abort(400)
        portions.append((src,first,last))
    else:
        entries=d.get('chapters')
        if not isinstance(entries,list) or not entries:raise Problem('请先选择章节。')
        selected={};group=None
        for e in entries:
            i=e['id']
            if i not in selected:
                b=book(i)
                if b['private'] and (not unlocked.get(i) or d.get('tokens',{}).get(i)!=unlocked[i]):abort(403)
                key=(b['private'],b['demo'],b['series'].strip().casefold() or i)
                if group and group!=key:raise Problem('请一次选择同一部作品。')
                group=key
                src=folder(b)/b['source']
                if not src.is_file() or src.is_symlink():raise Problem('原稿不可用，请检查书库。')
                if not b['demo'] and not verified(src,b['digest']):raise Problem('原稿已变化，已停止处理。请检查源文件。')
                selected[i]=(src,set(chapter_bounds(b))-hidden_ranges(i))
            src,bounds=selected[i]
            first,last=e['start'],e['end']
            if type(first)!=int or type(last)!=int or (first,last) not in bounds:raise Problem('章节已变更，请重新勾选。')
            bounds.remove((first,last))
            portions.append((src,first,last))
    tone=d.get('tone',None)
    if 'tone' not in d:tone=default_tone()
    if tone not in sr_store.TONES:abort(400)
    pages=[];stores={};proof=hashlib.sha256(f'{method}:{tone}'.encode())
    for src,first,last in portions:
        if method=='cugan':
            try:cugan.check(HOME)
            except cugan.ModelError as e:raise Problem(str(e))
        if src not in stores:stores[src]=sr_store.Store(src)
        store=stores[src]
        proof.update(f'{store.version}:{first}:{last};'.encode())
        pages.extend((store,n) for n in range(first,last+1))
    return pages,method,tone,proof.hexdigest()

@route('sr-plan','POST')
def sr_info():
    pages,method,tone,proof=sr_plan(request.json)
    hits=sum(method in s.available(n) and page_cached(s,n,method) for s,n in pages)
    return dict(total=len(pages),hits=hits,tone=tone,proof=proof,free=shutil.disk_usage(HOME).free)

def run_sr(pages,method,tone):
    reason='';done=hits=large=failed=0
    try:
        for store,n in pages:
            if _sr_cancel.is_set():break
            state='failed'
            try:
                _,state=sr_page(store,n,method,True)
                if state!='large':store.remember(n,method,tone)
                if state=='hit':hits+=1
                if state=='large':large+=1
            except RuntimeError:
                if desktop.WINDOWS and method!='anime':
                    failed+=1
                    reason='显卡超分未完成，请检查 Vulkan 驱动和运行库，或切换至 Anime4K'
                    break
                failed+=1
            except cugan.ModelError as e:
                reason=str(e);break
            except BufferError:
                reason='本机空间不足，请清理空间后重试';break
            except OSError:
                reason='文件已变更或读写失败，请检查书库与可用空间';break
            except Exception:
                failed+=1
            done+=1
            with _sr_lock:_sr_state.update(done=done,hits=hits,large=large,failed=failed)
            if state!='hit' and _sr_cancel.wait(.04):break
    except Exception:reason='处理异常，请重新选择未完成的章节'
    finally:
        with _sr_lock:
            _sr_state.update(active=False,reason=reason,stopped=_sr_cancel.is_set() and done<len(pages))

@route('sr-start','POST')
def start_sr():
    with changes,_sr_lock:
        if _sr_state['active']:raise Problem('已有提前超分任务在运行。')
        pages,method,tone,proof=sr_plan(request.json)
        if request.json.get('proof')!=proof:raise Problem('文件或设置已改变，请重新核对。')
        _sr_cancel.clear()
        _sr_state.clear()
        _sr_state.update(active=True,job=uid(),method=method,tone=tone,total=len(pages),done=0,hits=0,large=0,failed=0)
        threading.Thread(target=run_sr,args=(pages,method,tone),daemon=True).start()
        return dict(_sr_state)

@route('sr-progress')
def sr_progress():
    with _sr_lock:return dict(_sr_state)

@route('sr-stop','POST')
def stop_sr():
    with _sr_lock:
        if _sr_state.get('job')==request.json.get('job') and _sr_state['active']:_sr_cancel.set()
    return dict(ok=True)

@route('sr-clear','POST')
def clear_sr():
    with changes,_sr_lock:
        if _sr_state['active'] or busy()['busy']:raise Problem('请先停止超分或等待制作完成。')
        with enrich.gpu:
            sr_store.usage(clear=True)
            enrich.upscale.cache_clear()
    return dict(ok=True)

@route('position/<code>','POST')
def position(code):
    d=request.json
    src,identity,count=session(code,closing=d.get('closed') is True)
    page=int(d['page'])
    if not 1<=page<=count:abort(400)
    sql('''insert into positions values(?,?,?,?) on conflict(key) do update set
        page=excluded.page,settings=excluded.settings,stamp=excluded.stamp where excluded.stamp>=positions.stamp''',
        identity,page,json.dumps(d['settings']),int(d['stamp']))
    stamp=int(d['stamp'])
    local=d['settings']
    if local.get('direction','auto') in ('auto','rtl','ltr','vertical','scroll') and local.get('layout','single') in ('single','double'):
        sql('''insert into reading_modes values(?,?,?,?) on conflict(key) do update set
            direction=excluded.direction,layout=excluded.layout,stamp=excluded.stamp where excluded.stamp>=reading_modes.stamp''',
            identity,local.get('direction','auto'),local.get('layout','single'),stamp)
    shared={k:local[k] for k in ('paper','light','magnify','fit','stretchY') if k in local}
    sql('insert into view_settings values(1,?,?) on conflict(id) do update set opts=excluded.opts,stamp=excluded.stamp where excluded.stamp>=view_settings.stamp',json.dumps(shared),stamp)
    sql('insert into offsets values(?,?,?) on conflict(key) do update set frac=excluded.frac,stamp=excluded.stamp where excluded.stamp>=offsets.stamp',identity,max(0,min(1,float(d.get('frac',0)))),stamp)
    if d.get('closed'):reading.pop(code,None)
    return dict(ok=True)
@route('edit/<i>','POST')
def edit(i):
    with changes:
        b=book(i);d=request.json
        if d.get('mode') not in ('sfw','nsfw'):abort(400)
        if b['status'] in ['制作中','排队中'] or any(i in j['ids'] and j['status'] in ink_jobs.active for j in print_queue.jobs()):raise Problem('请先完成或取消相关任务。')
        title=check_name(d.get('title'))
        if not isinstance(d.get('series'),str):abort(400)
        try:part=max(0,min(9999,int(d.get('part') or 0)))
        except (ValueError,TypeError):raise Problem('请输入有效的分段序号。')
        if not b['demo'] and d['mode']=='nsfw' and not b['private']:
            path=book_directory(b)
            # Check the entire set before moving any plaintext or changing the shelf.
            assets=managed_assets(b,path)
            for name,expected in assets.items():
                preflight_asset(path,name,expected)
            protect_collections(i)
            # A marker alone cannot prove a prior migration finished. Retry every managed file.
            sql('insert or ignore into protected_ids values(?)',i)
            vault.migrate(path,assets)
        if b['series']!=d['series'].strip()[:80] or b['private']!=int(d['mode']=='nsfw'):pair_books(i,None)
        if b['source'].endswith('.pdf') and 'volume' in d:
            old=sql('select info from descriptions where id=?',i)
            info=json.loads(old[0]['info']) if old else {}
            if part!=info.get('part'):info.pop('partName',None)
            info.update(volume=str(d['volume']).strip()[:40],part=part)
            if info['part'] and not info['volume']:info['volume']='分段'
            sql('insert or replace into descriptions values(?,?)',i,json.dumps(info))
        if not b['demo'] and b['private']:
            sql('insert or ignore into protected_ids values(?)',i)
        if bool(b['private'])!=(d['mode']=='nsfw'):print_queue.release_history(i)
        sql('update books set title=?,series=?,private=? where id=?',title,d['series'].strip()[:80],int(d['mode']=='nsfw'),i)
        unlocked.pop(i,None);cover_keys.pop(i,None);cover_expiry.pop(i,None)
        for code,entry in list(reading.items()):
            if entry[1].split(':',1)[0]==i:reading.pop(code,None)
    return dict(ok=True)
@route('forget/<i>','POST')
def forget(i):
    with changes:
        b=book(i)
        if b['demo'] or b['status'] in ['制作中','排队中']:raise Problem('此书暂不能移除。')
        print_queue.release_history(i)
        with connect() as con:
            con.execute('delete from submissions where member=?',(i,))
            con.execute('delete from hidden_chapters where member=?',(i,))
            con.execute('delete from books where id=?',(i,))
        unlocked.pop(i,None)
    return dict(ok=True)
@route('storage')
def storage():
    stats=sql('select loc,sum(bytes) as size,count(*) as n from books where demo=0 group by loc')
    for item in stats:
        loc=location(item['loc']);item['free']=shutil.disk_usage(loc['path']).free if ishere(loc) else None
        item['export']=sum(x['size'] for r in sql('select exports from books where loc=? and demo=0',item['loc']) for x in json.loads(r['exports']))
    cache=sum(p.stat().st_size for p in v4.cache.glob('*.png') if p.is_file())
    return dict(stats=stats,cache=cache,srBytes=sr_store.usage())
@route('clear','POST')
def clear():
    with changes:
        if sql("select 1 from books where status in ('制作中','排队中')"):raise Problem('请等制作完成再清理。')
        for p in v4.cache.glob('*.png'):
            if re.fullmatch('[a-f0-9]{64}.png',p.name) and not p.is_symlink():p.unlink(missing_ok=True)
    return dict(ok=True)
_tone_runs={}
_tone_guard=threading.Lock()

@route('tone-progress','POST')
def tone_progress():
    ticket=request.json.get('ticket')
    if not isinstance(ticket,str) or not re.fullmatch('[0-9a-f]{32}',ticket):abort(400)
    with _tone_guard:
        run=_tone_runs.get(ticket)
        if not run:return dict(done=-1)
        if request.json.get('cancel') is True:run['cancel']=True
        return dict(done=run['done'])

@route('tone-suggest','POST')
def tone_suggest():
    samples=request.json.get('samples')
    tokens=request.json.get('tokens',{})
    ticket=request.json.get('ticket',uuid.uuid4().hex)
    if not isinstance(ticket,str) or not re.fullmatch('[0-9a-f]{32}',ticket):abort(400)
    if not isinstance(samples,list) or not 1<=len(samples)<=96 or not isinstance(tokens,dict):abort(400)
    pages=[];seen=set();private=set()
    for sample in samples:
        if not isinstance(sample,dict):abort(400)
        i,n=sample.get('id'),sample.get('page')
        if not isinstance(i,str) or type(n)!=int or (i,n) in seen:abort(400)
        seen.add((i,n));pages.append((i,n))
    run=dict(done=0,cancel=False)
    def verify():
        if run['cancel']:raise Problem('已停止灰阶分析。')
        if any(not unlocked.get(i) or tokens.get(i)!=unlocked[i] for i in private):abort(403)
    def images():
        for i,n in pages:
            b=book(i)
            if b['private']:private.add(i)
            verify()
            if not 1<=n<=b['pages']:abort(400)
            src=folder(b)/b['source']
            if not src.is_file() or src.is_symlink():raise Problem('无法读取原稿，请检查存储位置。')
            yield reader.render(src,n)
            run['done']+=1
    with _tone_guard:
        if ticket in _tone_runs:abort(409)
        _tone_runs[ticket]=run
    try:
        result=engine.suggest_tone(images())
        verify()
        return result
    finally:
        with _tone_guard:_tone_runs.pop(ticket,None)

def checked_tuning(values):
    limits=((0,90),(0,55),(-50,50),(-50,50))
    if not isinstance(values,list) or len(values)!=4 or any(type(v)!=int or not lo<=v<=hi for v,(lo,hi) in zip(values,limits)):
        abort(400)
    return values

@route('tone-presets','POST')
def tone_presets():
    d=request.json
    shelf,op=d.get('shelf'),d.get('action')
    if shelf not in ('sfw','nsfw') or op not in ('list','save','delete'):abort(400)
    with changes:
        if op!='list':
            name=d.get('name')
            if not isinstance(name,str) or not 1<=len(name.strip())<=32 or not name.isprintable():abort(400)
            name=name.strip()
            if op=='save':
                edition=d.get('edition')
                if edition not in ('A','B','C','D','E'):abort(400)
                tuning=checked_tuning(d.get('tuning'))
                if sql('select 1 from tones where shelf=? and name=?',shelf,name):
                    raise Problem('预设名称已使用，请换个名字。')
                if first('select count(*) as n from tones where shelf=?',shelf)['n']>=30:
                    raise Problem('最多保存 30 个预设，请先删除不用的预设。')
                sql('insert into tones values(?,?,?,?)',shelf,name,edition,json.dumps(tuning))
            else:sql('delete from tones where shelf=? and name=?',shelf,name)
        return dict(items=[dict(row,tuning=json.loads(row['tuning'])) for row in sql('select name,edition,tuning from tones where shelf=? order by rowid desc',shelf)])

def model_check(opts):
    if opts.get('model')=='cugan' and opts.get('clean',True):
        try:cugan.check(HOME)
        except cugan.ModelError as e:raise Problem(str(e))

def model_cache(src,opts):
    if opts.get('model')=='off' or not opts.get('clean',True):return None
    store=sr_store.Store(src)
    return lambda n:store.gray(n,opts.get('model','anime'))

def build_options(d):
    for k,values in dict(mode=['rtl','ltr','strip'],edition=['A','B','C','D','E'],pair=['auto','cover','off','all'],layout=['auto','split','land'],target=['mail','web'],quality=[85,95]).items():
        if d.get(k) not in values:abort(400)
    opts={k:d[k] for k in ['mode','edition','pair','layout','quality']}
    model=d.get('model','off' if d['edition']=='C' else 'anime')
    if model not in ('off',*sr_store.METHODS) or d.get('strategy','compress') not in ('compress','split'):abort(400)
    opts.update(model=model,strategy=d.get('strategy','compress' if d['target']=='web' else 'split'))
    if 'tuning' in d:opts['tuning']=checked_tuning(d['tuning'])
    opts.update(sideways=bool(d.get('sideways')),clean=(d['edition']!='C' or model!='off'),style='bright',trim=bool(d.get('trim')),fill=bool(d.get('fill')))
    if opts['layout']=='split' or opts['mode']=='strip':opts['pair']='off'
    return opts

def page_marks(raw,count,opts):
    if not raw:return {}
    if not isinstance(raw,dict):abort(400)
    marks={}
    for key,action in raw.items():
        if not key.isdecimal() or len(key)>8 or action not in ('join','single','split'):abort(400)
        n=int(key)
        if n<1 or n>count or (action=='join' and n>=count):raise Problem('拼页标记超出本章范围。')
        marks[n]=action
    if any(v=='join' and i+1 in marks for i,v in marks.items()):raise Problem('拼页标记重叠，请重新选择。')
    if 'split' in marks.values() and opts['mode']=='strip':raise Problem('条漫分页不支持对半切分。')
    if 'join' in marks.values() and (opts['mode']=='strip' or opts['layout']=='split'):
        raise Problem('已指定拼页，请先切换到左右阅读和跨页横屏，或清除标记。')
    return marks

@route('proof/<i>','POST')
def proof(i):
    import base64
    b=access(i);d=request.json
    opts=build_options(d);model_check(opts)
    start,end,n=d['start'],d['end'],d['page']
    if not 1<=start<=end<=b['pages'] or not 1<=n<=end-start+1:abort(400)
    marks=page_marks(d.get('marks'),end-start+1,opts)
    src=folder(b)/b['source']
    def load(p):return engine.np.asarray(reader.render(src,p,full=True).convert('L'))
    a=load(start+n-1)
    next_page=load(start+n) if start+n<=end else None
    if marks.get(n-1)=='join':raise Problem('此页已与上一页拼合，请查看上一页。')
    result=engine.pair_result(a,next_page,opts['mode'],opts['pair'],n,marks,opts['edition']) if next_page is not None else None
    if result:originals=[result[0]]
    else:originals=[a]+([] if next_page is None else [next_page])
    images=[]
    for original in originals:
        for piece,land in engine.arrange(original,bool(result),opts['mode'],opts['layout'],opts['trim']):
            frame=engine.page_canvas(piece,land,opts['fill'])
            img=Image.fromarray(frame);size=img.size
            img.thumbnail((1200,850));buf=io.BytesIO()
            img.save(buf,'JPEG',quality=90)
            images.append(dict(size=size,data=base64.b64encode(buf.getvalue()).decode('ascii')))
            if len(images)>=2:break
        if len(images)>=2:break
    if not result and opts['mode']=='rtl':images.reverse()
    return dict(images=images,paired=bool(result),note=result[1] if result else ('单页' if next_page is None else '保持独立'))

# One live preview per window. Keep page bytes in RAM only, for at most ten idle minutes.
_preview_guard=threading.Lock()
_preview_worker=threading.Lock()
_preview_id=None
_preview_pages={}
_preview_timer=None

def take_preview(token):
    global _preview_id,_preview_pages,_preview_timer
    with _preview_guard:
        if not token or token!=_preview_id:return {}
        if _preview_timer:_preview_timer.cancel()
        _preview_timer=None
        pages=_preview_pages
        _preview_id=None
        _preview_pages={}
        return pages

class PreviewPages(dict):
    def __init__(self):
        super().__init__()
        self.layers={}

@route('preview/open','POST')
def preview_open():
    global _preview_id,_preview_pages,_preview_timer
    with _preview_guard:
        if _preview_timer:_preview_timer.cancel()
        _preview_id=secrets.token_urlsafe(20)
        _preview_pages=PreviewPages()
        _preview_timer=threading.Timer(600,take_preview,args=(_preview_id,))
        _preview_timer.daemon=True
        _preview_timer.start()
        return dict(token=_preview_id)

@route('preview/close','POST')
def preview_close():
    take_preview(request.json.get('previewToken'))
    return dict(ok=True)

def preview_cache(token):
    global _preview_timer
    with _preview_guard:
        if not token or token!=_preview_id:raise Problem('预览已关闭或超时，请返回后重新预览。')
        _preview_timer.cancel()
        _preview_timer=threading.Timer(600,take_preview,args=(token,))
        _preview_timer.daemon=True
        _preview_timer.start()
        return _preview_pages

def preview_source(i):
    b=access(i);d=request.json
    opts=build_options(d);model_check(opts)
    start,end,n=d['start'],d['end'],d['page']
    if not all(type(v)==int for v in (start,end,n)) or not 1<=start<=end<=b['pages'] or not 1<=n<=end-start+1:abort(400)
    marks=page_marks(d.get('marks'),end-start+1,opts)
    if marks.get(n-1)=='join':raise Problem('本页和上一页拼合，请查看上一页。')
    src=folder(b)/b['source']
    if not src.is_file() or src.is_symlink():raise Problem('原稿不可用，请检查书库。')
    if d.get('single') is True and (start!=1 or end!=b['pages'] or src.suffix=='.epub'):abort(400)
    images=(reader.render(src,j,full=True) for j in range(start+n-1,end+1))
    return src,opts,marks,images,n,end-start+1

@route('preview/scan/<i>','POST')
def preview_scan(i):
    token=request.json.get('previewToken')
    preview_cache(token)
    src,opts,marks,images,n,count=preview_source(i)
    rows=[];cursor=n
    try:
        for first,last,_,_,note,details in engine.groups(images,opts['mode'],opts['pair'],marks,opts['edition'],n-1):
            if first!=last:
                kind='manual' if marks.get(first)=='join' else 'auto' if opts['pair']=='auto' else 'forced'
                rows.append(dict(page=first,kind=kind,note=note))
            elif 'review' in details:
                rows.append(dict(page=first,kind='review',note=details['review']))
            cursor=last+1
            if cursor>=n+12 or cursor>count:break
    except Exception:raise Problem('无法检测拼页，请检查原稿是否完整。')
    finally:images.close()
    preview_cache(token);access(i)
    return dict(rows=rows,next=cursor)

@route('preview/render/<i>','POST')
def preview_render(i):
    import base64
    d=request.json;token=d.get('previewToken')
    part=d.get('piece',0)
    if type(part)!=int or part< -1:abort(400)
    with _preview_worker:
        pages=preview_cache(token)
        src,opts,marks,images,n,_=preview_source(i)
        trial=dict(piece=part,offset=n-1)
        try:
            with tempfile.TemporaryDirectory(dir=sessionpath,prefix='ink-preview-') as tmp:
                out=Path(tmp);v4.policy.directory=out
                page=engine.render(src,out,images=images,stored=model_cache(src,opts) if d.get('reuseSR',True) else None,first=d['start'],marks=marks,trial=trial,reuse=pages,log=lambda _:None,**opts)[0]
                k=opts['edition']
                def encode(name):return base64.b64encode((out/name).read_bytes()).decode('ascii')
                result=dict(before=encode('before.jpg'),after=encode(k+'1.jpg'),note=page['note'],
                            treatment=page[k],size=page['size'],**trial)
        except cugan.ModelError as e:raise Problem(str(e))
        except Exception:raise Problem('生成预览失败。请检查原稿与剩余空间，或关闭超分后重试。')
        finally:
            images.close()
            v4.policy.directory=None
        preview_cache(token);access(i)
        return result

def reused_note(pages):
    count=sum(p.get('reused',0) for p in pages)
    return f' · 复用超分 {count} 页' if count else ''

def progress_meter(total):
    print_queue.pages(0,total)
    started=print_queue.active_time()
    def describe(n):
        print_queue.pages(n,total)
        prefix=f'已处理原稿 {n}/{total} · {100*n//total}%'
        if 1<n<total:
            seconds=max(1,round((print_queue.active_time()-started)*(total-n)/n))
            return prefix+(' · 预计还需约 '+(f'{seconds//60} 分 {seconds%60} 秒' if seconds>=60 else f'{seconds} 秒'))
        return prefix
    return describe

def produce(i,opts,target,reuse=None,reuse_sr=True):
    b=book(i);opts=dict(opts)
    return make_collection([(b,1,b['pages'],b['title'],opts.pop('marks',{}))],opts,target,b['title'],'',reuse,reuse_sr=reuse_sr)

@route('build/<i>','POST')
def build(i):
    with changes:
        b=access(i);d=request.json
        if hidden_ranges(i):raise Problem('请勾选目录中保留的章节制作。')
        if b['source'].endswith('.epub'):raise Problem('EPUB 可以直接打开阅读。')
        if b['status'] in ['制作中','排队中']:raise Problem('此书已在制作队列。')
        folder(b)
        opts=build_options(d)
        opts['marks']=page_marks(d.get('marks'),b['pages'],opts)
        model_check(opts)
        rows=[[i,1,b['pages'],b['title'],opts.pop('marks')]]
        plan=dict(opts=opts,target=d['target'],title=b['title'],replace=None,reuse=bool(d.get('reuseSR',True)))
        return print_queue.enqueue('single',[i],rows,plan,d,d.get('previewToken'))
@route('show-file/<i>','POST')
def show_file(i):
    b=access(i);name=request.json.get('name')
    if b['private'] or (b['demo'] and not name):abort(403)
    if name:
        record=next((f for f in visible_exports(b) if f['name']==name and f.get('digest')==request.json.get('digest')),None)
        if not record:raise Problem('成品已变化，请刷新后重试。')
        asset=output_asset(b,record)
    else:asset=folder(b)/b['source']
    if isinstance(asset,vault.Asset):raise Problem('加密文件只能在墨架内查看。')
    if not asset.is_file() or asset.is_symlink():raise Problem('文件不可用，请检查磁盘连接。')
    return dict(path=str(asset))

@route('output/<i>/<int:n>')
def output(i,n):
    b=access(i);records=visible_exports(b)
    if not 0<=n<len(records):abort(404)
    f=output_asset(b,records[n])
    if isinstance(f,vault.Asset):raise Problem('加密成品仅可在墨架内阅读或发送到 Kindle。')
    if not f.is_file() or f.is_symlink():raise Problem('无法打开成品，请检查磁盘和同步状态。')
    return dict(path=str(f))
@route('mail-settings')
def mail_info():
    try:
        data=kindle_mail.settings()
        return {k:data[k] for k in ('sender','recipient','provider','host','port','security')}
    except Exception:return dict(sender='',recipient='')

@route('mail-settings','POST')
def mail_update():
    with changes:
        if busy()['busy']:raise Problem('请等待当前制作或发送结束。')
        if request.content_length is None or request.content_length>4096:abort(400)
        data=request.json
        if not isinstance(data,dict):abort(400)
        try:
            if data.get('clear') is True:kindle_mail.clear()
            else:
                if not all(isinstance(data.get(k),str) for k in ('sender','recipient','secret')):abort(400)
                kindle_mail.save(data['sender'].strip(),data['recipient'].strip(),data['secret'].strip(),
                    **{k:data[k] for k in ('provider','host','port','security') if k in data})
        except ValueError as e:raise Problem(str(e) if type(e) is ValueError else '请检查邮箱配置。')
        except Exception:raise Problem('未能更新设置，请检查本机系统凭据存储和目录权限。')
    return dict(ok=True)

@route('recipient')
def recipient():
    try:
        conf=kindle_mail.settings()
        return dict(address=conf['recipient'],sender=conf.get('sender',''),limit=kindle_mail.budget(conf))
    except Exception:return dict(address='')

def job_state(ids,status,msg):
    if print_queue.event(status,msg):return
    with connect() as conn:
        if status=='排队中':
            stamp=time.time()
            conn.executemany('insert or replace into last_jobs values(?,?)',[(i,stamp) for i in ids])
        conn.executemany('update books set status=?,progress=? where id=?',[(status,msg,i) for i in ids])

def direct_asset(b,name):
    if b['demo']:raise Problem('样书不支持直发。')
    if name:
        entry=next((f for f in visible_exports(b) if f['name']==name),None)
        if not entry:raise Problem('成品已变更，请重新选择。')
        src=output_asset(b,entry)
        digest=entry.get('digest')
    else:
        src=folder(b)/b['source']
        digest=b['digest']
    if src.suffix.lower()!='.epub' or not digest:raise Problem('请选择可校验的 EPUB。')
    if not src.is_file() or src.is_symlink():raise Problem('文件不可用，请检查磁盘连接。')
    return src,digest

def direct_groups(src,cap,ranges=None):
    # Plan using the uncompressed size of each original image plus XHTML/ZIP overhead.
    if not ranges and src.stat().st_size<=cap:return []
    _,files,rtl=reader.info(src)
    if not files:raise Problem('此 EPUB 含文字排版，不能按原图选章或分册。请使用制作并发送。')
    groups=[];part=[];used=0
    with vault.archive(src) as z:
        if 'META-INF/encryption.xml' in z.namelist():raise Problem('含加密资源，无法按原图分册。')
        selected={n for a,b in ranges for n in range(a,b+1)} if ranges else None
        if selected is not None and (not selected or min(selected)<1 or max(selected)>len(files)):raise Problem('请重新核对章节范围。')
        for n,f in enumerate(files,1):
            if selected is not None and n not in selected:continue
            amount=z.getinfo(f).file_size+2048
            if amount+300000>cap:raise Problem('单页原图超过邮件限额，请改用制作并发送。')
            if part and used+amount+300000>cap:groups.append(part);part=[];used=0
            part.append((n,f));used+=amount
    if part:groups.append(part)
    return groups

def original_volumes(src,out,stem,cap,progress,ranges=None):
    parts=direct_groups(src,cap,ranges)
    if not parts:return [src]
    rtl=reader.info(src)[2]
    toc={p['page']:p['title'] for p in enrich.parse(src).get('toc',[])}
    starts={a:k for k,(a,_) in enumerate(ranges or [],1)}
    results=[]
    with vault.archive(src) as z:
        spreads,turned=spread_flags(z)
        for index,part in enumerate(parts,1):
            progress(f'正在原图分册并校验 {index}/{len(parts)} · 未发送')
            pages=[]
            name=f'{stem}-第{index:02d}册' if len(parts)>1 else stem+'-选章'
            for n,path in part:
                raw=z.read(path)
                with Image.open(io.BytesIO(raw)) as im:
                    fmt={'JPEG':'jpg','PNG':'png','GIF':'gif'}.get(im.format)
                    if not fmt:raise Problem('原图格式不适合直接分册，请改用制作并发送。')
                    meta=dict(size=im.size,asset=f'image-{n}.{fmt}',ext=fmt,spread=n in spreads,turned=n in turned)
                    if ranges and n in starts:meta['chapter']=f'第 {starts[n]} 节 · P{n}'
                    elif n in toc:meta['chapter']=toc[n]
                    elif not pages:meta['chapter']=name
                (out/meta['asset']).write_bytes(raw)
                pages.append(meta)
            engine.publish(out,pages,'R',name,rtl)
            path=out/(name+'.epub')
            if path.stat().st_size>cap:raise Problem('分册后仍超过限额，请改用制作并发送。')
            engine.validate(path)
            results.append(path)
            for page in pages:(out/page['asset']).unlink()
    return results

def chapter_bounds(b):
    meta=sql('select info from descriptions where id=?',b['id'])
    toc=shared_toc(b,json.loads(meta[0]['info'])) if meta else []
    starts=[x['page'] for x in toc] or [1]
    return list(zip(starts,[n-1 for n in starts[1:]]+[b['pages']]))

def destination_key(address):
    return hashlib.sha256(address.strip().casefold().encode()).hexdigest()

def save_submissions(address,rows,partial=False):
    # Store only accepted mail, never the address, subject, title or file path.
    stamp=time.time_ns()//1000000
    dest=destination_key(address)
    with connect() as con:
        for row in rows:
            con.execute('''insert into submissions values(?,?,?,?,?,?)
                on conflict(recipient_key,member,first_page,last_page)
                do update set stamp=excluded.stamp,partial=excluded.partial
                where excluded.partial=0 or submissions.partial=1''',
                (dest,row['id'],row['start'],row['end'],stamp,int(partial)))

def repeat_warning(data,address):
    # Resolve linked editions at check time, so unlinking two files takes effect immediately.
    dest=destination_key(address)
    variants={v['member']:v['groupid'] for v in sql('select * from variants')}
    def identity(i,a,z):return (variants.get(i,i),a,z)
    history={}
    for row in sql('select * from submissions where recipient_key=?',dest):
        k=identity(row['member'],row['first_page'],row['last_page'])
        history[k]=max(history.get(k,(False,0)),(not row['partial'],row['stamp']))
    matches=[];selection=[]
    for idx,row in enumerate(data['chapters']):
        key=identity(row['id'],row['start'],row['end'])
        selection.append(key)
        if key in history:
            complete,stamp=history[key]
            matches.append(dict(index=idx,stamp=stamp,partial=not complete))
    if matches:
        proof=hashlib.sha256(json.dumps([dest,selection,matches]).encode()).hexdigest()
        if data.get('repeatProof')!=proof:
            return dict(ok=False,repeats=matches,proof=proof)

def direct_options(d,versions=None):
    rows=d.get('chapters')
    if not isinstance(rows,list) or not rows:raise Problem('请先勾选章节。')
    first_book=book(rows[0]['id'])
    group=[first_book]
    if first_book['series']:
        group=[b for b in sql('select * from active_books where private=? and demo=0',first_book['private'])
               if b['series'].casefold().strip()==first_book['series'].casefold().strip()]
    group={b['id']:b for b in group if not b['demo']}
    variants={v['member']:v['groupid'] for v in sql('select * from variants')}
    def identity(i,a,z):return (variants.get(i,i),a,z)
    wanted={};bounds={}
    for row in rows:
        i,a,z=row['id'],row['start'],row['end']
        if i not in group or type(a)!=int or type(z)!=int:raise Problem('请选择同一作品中的章节。')
        if i not in bounds:bounds[i]=set(chapter_bounds(group[i]))-hidden_ranges(i)
        k=identity(i,a,z)
        if (a,z) not in bounds[i] or k in wanted:raise Problem('章节有变化，请重新选择。')
        wanted[k]=group[i]['pages']
    originals=[];exports=[]
    for i,b in group.items():
        def add(pool,name,coverage,total):
            matched={k:rg for k,rg in coverage if k in wanted}
            if not matched:return
            try:
                src,digest=direct_asset(b,name)
                if not verified(src,digest):return
                size=src.stat().st_size
            except (OSError,Problem,ValueError):return
            pool.append((i,name,size,total,matched))
        if b['source'].lower().endswith('.epub'):
            coverage=[(k,k[1:]) for k,pages in wanted.items() if k[0]==variants.get(i,i) and pages==b['pages']]
            add(originals,'',coverage,b['pages'])
        for f in visible_exports(b):
            # Legacy split volumes have no safe reverse mapping to original chapters.
            if not f.get('master',True) or re.search(r'-(?:网传|邮件)(?:-第\d+册|Q\d+)\.epub$',f['name']):continue
            if f.get('selection'):
                coverage=[(identity(j,a,z),(u,v)) for j,a,z,u,v in f['selection'] if j in group]
            else:
                members=f.get('members',[i])
                if len(members)!=f.get('chapters',1) or not all(j in group for j in members):continue
                if 'members' not in f:
                    keys=[identity(i,a,z) for a,z in chapter_bounds(b)]
                else:
                    if any(len(chapter_bounds(group[j]))!=1 for j in members):continue
                    keys=[identity(j,1,group[j]['pages']) for j in members]
                if len(keys)>1:
                    if not set(keys)<=wanted.keys():continue
                    # Only the full set is known for old compilations.
                    coverage=[(key,(1,f['pages'])) for key in keys]
                else:coverage=[(keys[0],(1,f['pages']))]
            add(exports,f['name'],coverage,f['pages'])
    created={(i,f['name']):f.get('created',0) for i,b in group.items() for f in json.loads(b['exports'])}
    exports.sort(key=lambda item:created.get(item[:2],0),reverse=True)
    positions={k:n for n,k in enumerate(wanted)}
    picks=d.get('picks')
    if picks is not None and (not isinstance(picks,list) or len(picks)!=len(wanted)):
        raise Problem('请重新选择发送版本。')
    if versions is not None:
        versions.extend([] for _ in wanted)
        for i,name,size,total,match in exports+originals:
            for k in match:
                versions[positions[k]].append(dict(id=i,filename=name))
    choices=[]
    for pool in (exports+originals,originals+exports):
        left=set(wanted);entries=[]
        for i,name,size,total,match in pool:
            keys=[k for k in wanted if k in left and k in match
                  and (picks is None or picks[positions[k]]==dict(id=i,filename=name))]
            if not keys or (len(match)>1 and len(set(match.values()))==1 and len(keys)!=len(match)):continue
            ranges=sorted(set(match[k] for k in keys))
            complete=ranges[0][0]==1 and ranges[-1][1]==total and all(x[1]+1==y[0] for x,y in zip(ranges,ranges[1:]))
            if not complete and not name:
                try:
                    if not reader.info(direct_asset(group[i],name)[0])[1]:continue
                except Exception:continue
            entries.append((positions[keys[0]],dict(id=i,filename=name,size=size,ranges=[] if complete else [list(r) for r in ranges],indexes=[positions[k] for k in keys])))
            left.difference_update(keys)
            if not left:break
        result=[e for _,e in sorted(entries,key=lambda x:x[0])]
        if not left and result not in choices:choices.append(result)
    return choices

@route('direct-options','POST')
def available_direct():
    data=request.json
    versions=[]
    choices=direct_options(data,versions)
    if not data.get('probe'):return dict(choices=choices)
    valid=True
    for i in dict.fromkeys(row['id'] for row in data['chapters']):
        b=book(i)
        try:
            if not verified(folder(b)/b['source'],b['digest']):
                valid=False;break
        except (OSError,Problem):
            valid=False;break
    return dict(choices=choices,sourceReady=valid,versions=versions)

def delivery_title(b):
    """Use the library work title, never a version key, as the public document name."""
    title=(b.get('series') or b['title']).strip()
    title=re.sub(r'(?i)\.epub$','',title)
    title=re.sub(r'(?i)-[abcd]-[0-9a-f]{6,12}(?:-(?:网传|邮件)(?:Q\d+|-第\d+册))?$','',title)
    title=re.sub(r'[\\/:*?"<>|\x00-\x1f]', '_',title).strip(' .')
    title=title.encode('utf-8')[:235].decode('utf-8','ignore').rstrip(' .') or '墨架'
    if re.fullmatch(r'(?i)(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(?:\..*)?',title):title='_'+title
    return title

def delivery_copy(src,directory,title,generated):
    """Prepare an isolated attachment. Keep page bytes, IDs and the on-disk master intact."""
    import zipfile
    from xml.sax.saxutils import escape
    directory.mkdir()
    target=directory/(title+'.epub')
    with zipfile.ZipFile(src) as z:
        # Keep unmodified imported documents byte-identical. Also handle old InkShelf exports imported again.
        rewrite={}
        if ('book.opf' in z.namelist() and 'META-INF/signatures.xml' not in z.namelist()
            and z.getinfo('book.opf').file_size<12000000):
            opf=z.read('book.opf')
            if generated or (b'<dc:creator>InkShelf</dc:creator>' in opf and
                             re.search(rb'-[ABCDE]-[a-f0-9]{6,12}(?:-|<)',opf)):
                label=escape(title).encode('utf-8')
                for name,tag in [('book.opf',b'dc:title'),('nav.xhtml',b'h1')]:
                    if name not in z.namelist() or z.getinfo(name).file_size>12000000:continue
                    xml=z.read(name)
                    clean=re.sub(b'(<'+tag+b'>).*?(</'+tag+b'>)',lambda m:m[1]+label+m[2],xml,count=1,flags=re.S)
                    if clean!=xml:rewrite[name]=clean
        if rewrite:
            with zipfile.ZipFile(target,'x') as out:
                for item in z.infolist():
                    if item.filename in rewrite:out.writestr(item,rewrite[item.filename])
                    else:
                        import copy
                        with z.open(item) as reader_file,out.open(copy.copy(item),'w') as writer:
                            shutil.copyfileobj(reader_file,writer,1024*1024)
            engine.validate(target)
        else:shutil.copyfile(src,target)
    return target

# A short-lived handoff to the user's browser. Never invoke mail or the browser here.
WEB_LIMIT=190_000_000
WEB_SECONDS=1800
_web_lock=threading.RLock()
_web_files={}

def discard_web(token):
    with _web_lock:
        entry=_web_files.get(token)
        if not entry:return
        path,timer=entry
        try:shutil.rmtree(path)
        except FileNotFoundError:pass
        except OSError:
            raise Problem('临时文件正在使用，请在网页上传结束后再次清理。')
        timer.cancel()
        del _web_files[token]

def expire_web(token):
    try:discard_web(token)
    except Problem:
        with _web_lock:
            if token in _web_files:
                timer=threading.Timer(60,expire_web,(token,))
                timer.daemon=True
                _web_files[token]=(_web_files[token][0],timer)
                timer.start()

def close_web_files():
    for token in list(_web_files):
        try:discard_web(token)
        except Problem:pass

def web_entries(d):
    if d.get('job'):
        job=next((j for j in print_queue.jobs() if j['key']==d['job'] and j['private']==(d.get('mode')=='nsfw')),None)
        if not job or job['status']!='done' or not job['plan'].get('web') or not job['saved']:
            raise Problem('成品记录不可用，请从章节列表选择可用版本。')
        return [dict(id=job['ids'][0],filename=r['name'],digest=r['digest'],ranges=[]) for r in job['saved']]
    entries=d.get('entries')
    if not entries or entries not in direct_options(d):raise Problem('文件或所选版本已变化，请重新核对。')
    return entries

def web_book(d,i):
    b=book(i)
    if bool(b['private'])!=(d.get('mode')=='nsfw'):abort(403)
    if b['private'] and (not unlocked.get(i) or unlocked[i]!=d.get('tokens',{}).get(i)):abort(403)
    return b

def web_file(d,item,folder,number,count):
    b=web_book(d,item['id'])
    src,digest=direct_asset(b,item['filename'])
    if item.get('digest',digest)!=digest:raise Problem('成品版本已变化，请重新选择。')
    if not item['ranges'] and src.stat().st_size>WEB_LIMIT:
        raise Problem('文件超过 190 MB，请在制作并发送中选择网页上传和压成一本。')
    stem=delivery_title(b)
    if count>1:stem+='-第%02d册'%number
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        tmp=Path(tmp)
        snapshot=tmp/'source.epub'
        with src.open('rb') as inp,snapshot.open('xb') as out:
            shutil.copyfileobj(inp,out,1024*1024)
        if not verified(snapshot,digest):raise Problem('文件内容已变化，未准备网页副本。')
        file=snapshot
        if item['ranges']:
            if len(direct_groups(snapshot,WEB_LIMIT,item['ranges']))!=1:
                raise Problem('所选内容超过网页限额，请改用制作并发送并压成一本。')
            file,=original_volumes(snapshot,tmp,stem,WEB_LIMIT,lambda _:None,item['ranges'])
        copy=delivery_copy(file,tmp/'upload',stem,bool(item['filename'] or item['ranges']))
        if copy.stat().st_size>WEB_LIMIT:raise Problem('文件超过 190 MB，请重新压成一本。')
        web_book(d,item['id'])
        target=folder/copy.name
        copy.rename(target)
        return target

@route('web-copy','POST')
def web_copy():
    d=request.json
    if d.get('channel')!='web' or d.get('approved') is not True or d.get('mode') not in ('sfw','nsfw') or d.get('send') or d.get('recipient'):
        raise Problem('请先确认准备网页上传副本。')
    if not _web_lock.acquire(blocking=False):raise Problem('正在准备临时副本，请稍候。')
    try:
        if _web_files:raise Problem('请先清理上一批临时副本。')
        entries=web_entries(d)
        try:local=cugan.scratch(HOME)
        except cugan.ModelError:raise Problem('本机临时目录不可用，无法准备网页副本。')
        if local!=sessionpath.resolve():raise Problem('临时目录不可用。')
        directory=Path(tempfile.mkdtemp(prefix='ink-web-',dir=sessionpath))
        try:
            files=[web_file(d,e,directory,n,len(entries)) for n,e in enumerate(entries,1)]
            for item in entries:web_book(d,item['id'])
            token=uid()
            timer=threading.Timer(WEB_SECONDS,expire_web,(token,))
            timer.daemon=True
            _web_files[token]=(directory,timer)
            timer.start()
            return dict(token=token,path=str(files[0]),count=len(files),seconds=WEB_SECONDS)
        except BaseException:
            shutil.rmtree(directory,ignore_errors=True)
            raise
    finally:_web_lock.release()

@route('web-clean','POST')
def web_clean():
    discard_web(request.json.get('token'))
    return dict(ok=True)

@route('web-status')
def web_status():
    return dict(tokens=list(_web_files))

def direct_plan(d):
    if d.get('channel','mail')!='mail':raise Problem('请选择正确的发送方式。')
    entries=d.get('entries')
    if not entries or entries not in direct_options(d):raise Problem('文件或章节已变化，请重新选择。')
    account=recipient()
    if not account['address']:return dict(address='')
    plans=[]
    for item in entries:
        i=item['id'];name=item['filename'];b=book(i)
        if b['private'] and (not unlocked.get(i) or d.get('tokens',{}).get(i)!=unlocked[i]):abort(403)
        src,digest=direct_asset(b,name)
        parts=direct_groups(src,account['limit']*1000000,item['ranges'])
        stem=delivery_title(b)
        generated=bool(name and any(f['name']==name and f.get('master') for f in visible_exports(b)))
        plans.append(dict(**item,generated=generated,count=len(parts) or 1,repack=bool(parts),stem=stem,digest=digest,private=bool(b['private'])))
    return dict(**account,channel='mail',plans=plans,count=sum(p['count'] for p in plans),split=any(p['count']>1 for p in plans),
                partial=any(p['ranges'] for p in plans),chapters=d.get('chapters',[]))

@route('direct-info','POST')
def direct_info():
    try:return direct_plan(request.json)
    except (KeyError,ValueError):raise Problem('EPUB 已更改或无法读取，请核对原文件。')

def deliver_existing(ids,plan):
    done=0
    def progress(msg):job_state(ids,'制作中',msg)
    try:
        progress('发送前正在校验 EPUB · 未发送')
        with tempfile.TemporaryDirectory(dir=sessionpath,prefix='ink-direct-') as directory:
            queue=[]
            for idx,item in enumerate(plan['plans']):
                tmp=Path(directory)/str(idx);tmp.mkdir()
                i=item['id'];b=book(i)
                src,digest=direct_asset(b,item['filename'])
                stem=item['stem']
                snapshot=tmp/(stem+'.epub')
                h=hashlib.sha256()
                with src.open('rb') as source,snapshot.open('xb') as target:
                    while block:=source.read(1024*1024):
                        h.update(block);target.write(block)
                if h.hexdigest()!=item['digest'] or digest!=item['digest']:raise Problem('EPUB 内容与书库记录不符，已停止发送。')
                parts=original_volumes(snapshot,tmp,stem,plan['limit']*1000000,progress,item['ranges'])
                if len(parts)!=item['count'] or (parts[0]!=snapshot)!=item['repack']:raise Problem('分册数量已变更，请重新确认。')
                rows=[plan['chapters'][j] for j in item['indexes']]
                for j,f in enumerate(parts,1):
                    attach=delivery_copy(f,tmp/('out-'+str(j)),stem,item['generated'] or item['repack'])
                    if attach.stat().st_size>plan['limit']*1000000:raise Problem('附件超过限额，请重新制作。')
                    queue.append((attach,rows,j==len(parts)))
            for n,(f,rows,complete) in enumerate(queue,1):
                account=recipient()
                if any(account.get(k)!=plan[k] for k in ('sender','address','limit')):raise Problem('发件或收件配置已更改，请重新确认。')
                progress(f'发送第 {n}/{len(queue)} 册 · 已提交 {done} 册')
                try:receipt=print_queue.send(n,len(queue),f,plan['address'])
                except Exception:receipt='提交结果未知，请先核对已发送邮件。'
                if not receipt.startswith('发件服务器已接受邮件'):raise Problem(receipt)
                done+=1
                save_submissions(plan['address'],rows,partial=not complete)
            job_state(ids,'已完成',f'发件服务器已接受 {done} 册 · Kindle 入库待确认')
    except Exception as e:
        msg=str(e) if isinstance(e,Problem) else '请检查 EPUB、可用空间及书库连接。'
        job_state(ids,'发送未完成',f'已提交 {done}/{plan["count"]} 册 · '+msg)

@route('direct-send','POST')
def direct_send():
    data=request.json
    with changes:
        plan=direct_plan(data)
        if not plan.get('address') or not plan.get('sender') or data.get('approved')!=plan:
            raise Problem('发送信息已变化，请重新确认。')
        if data.get('autoArchive'):raise Problem('自动归档已暂停，请重新确认发送。')
        warning=repeat_warning(data,plan['address'])
        if warning:return warning
        ids=list(dict.fromkeys(p['id'] for p in plan['plans']+plan['chapters']))
        rows=[[r['id'],r['start'],r['end'],book(r['id'])['title'],{}] for r in plan['chapters']]
        clean={k:v for k,v in plan.items() if k not in ('sender','address','limit','chapters')}
        clean['chapters']=[dict(id=i,start=a,end=z) for i,a,z,*_ in rows]
        return print_queue.enqueue('direct',ids,rows,dict(direct=clean,account=plan),data)

def replacement_record(anchor,items,request):
    """A partial selection can never replace a compilation or a related source format."""
    if request is None:return None
    if not isinstance(request,dict):abort(400)
    expected=[[b['id'],a,z] for b,a,z,_,_ in items]
    found=[f for f in visible_exports(anchor) if f.get('master') and f['name']==request.get('name')
           and f.get('digest')==request.get('digest') and f.get('selection')==request.get('selection')
           and [row[:3] for row in f.get('selection',[])]==expected]
    if len(found)!=1:raise Problem('原成品或章节范围已变化，请重新选择。')
    f=found[0]
    if (not f.get('digest') or Path(f['name']).name!=f['name'] or f['name'].casefold()==anchor['source'].casefold()
        or not verified(output_asset(anchor,f),f['digest'])):
        raise Problem('待替换的 EPUB 已变化或离线，请保留为新版本。')
    return f

def register_collection(anchor,items,records,replace):
    # The new files are already checked. Only remove the selected version after committing the index.
    with changes:
        i=anchor['id'];current=book(i)
        previous=json.loads(current['exports'])
        old=replacement_record(current,items,replace)
        retired=[];staged=[]
        if old:
            retired=[old]
            if old.get('batch'):
                retired.extend(f for f in previous if f.get('master') is False and f.get('batch')==old['batch'])
        try:
            for f in retired:
                asset=output_asset(current,f)
                path=asset.file if isinstance(asset,vault.Asset) else asset
                if f!=old and not path.exists():continue
                stamp=file_stamp(asset)
                if path.parent.is_symlink() or not verified(asset,f['digest']):
                    raise Problem('旧版本已变化，未替换。')
                tmp=path.with_name('.ink-retire-'+uid())
                path.rename(tmp);staged.append((path,tmp))
                if file_stamp(tmp)[:4]!=stamp[:4]:raise Problem('旧版本已变化，未替换。')
            with connect() as c:
                c.execute('update books set exports=? where id=?',(json.dumps(records+[f for f in previous if f not in retired]),i))
                print_queue.commit(c,records)
                for f in retired:
                    for table in ('positions','offsets','reading_modes'):
                        c.execute('delete from '+table+' where key=?',(i+':'+f['name'],))
        except BaseException:
            for path,tmp in reversed(staged):tmp.rename(path)
            raise
        retired_keys={i+':'+f['name'] for f in retired}
        for code,entry in list(reading.items()):
            if entry[1] in retired_keys:reading.pop(code,None)
        for _,tmp in staged:
            try:tmp.unlink()
            except OSError:pass

def make_collection(items,opts,target,title,mail,reuse=None,replace=None,reuse_sr=True):
    anchor=items[0][0]
    ids=list(dict.fromkeys(it[0]['id'] for it in items))
    count=len(items)
    stage='准备制作'
    saved=False
    def progress(msg):job_state(ids,'制作中',msg)
    try:
        progress('准备制作 '+str(count)+' 话')
        dest(anchor).mkdir(exist_ok=True,parents=bool(anchor['demo']))
        k=opts['edition'];rtl=opts['mode']=='rtl'
        safe=re.sub(r'[^\w\- ·]','_',title)[:54].strip() or '漫画'
        name=safe+'-'+k+'-'+uid()[:12]
        with tempfile.TemporaryDirectory(dir=sessionpath,prefix='ink-build-') as tmp:
            tmp=Path(tmp);pages=[];v4.policy.directory=tmp
            completed=0;selection=[]
            meter=progress_meter(sum(e-s+1 for _,s,e,_,_ in items))
            for j,(b,start,end,label,marks) in enumerate(items,1):
                src=folder(b)/b['source']
                group=tmp/str(j);group.mkdir()
                prefix=f'制作第 {j}/{count} 话 · '
                stage=f'第 {j}/{count} 话，原稿第 {start} 页'
                progress(prefix+label)
                def log(msg):
                    if msg.startswith('已处理原稿'):progress(prefix+meter(completed+int(msg.split()[1])))
                def source_pages():
                    nonlocal stage
                    for n in range(start,end+1):
                        print_queue.checkpoint()
                        stage=f'第 {j}/{count} 话，原稿第 {n} 页附近'
                        yield reader.render(src,n,full=True)
                images=source_pages()
                chunk=engine.render(src,group,images=images,stored=model_cache(src,opts) if reuse_sr else None,first=start,log=log,marks=marks,reuse=reuse,**opts)
                completed+=end-start+1
                chunk[0]['chapter']=label
                for n,page in enumerate(chunk,1):
                    page['asset']=f'{j}/{k}{n}.jpg'
                selection.append([b['id'],start,end,len(pages)+1,len(pages)+len(chunk)])
                pages.extend(chunk)
                for preview_file in group.glob('o*.jpg'):preview_file.unlink()
            stage='封装主文件'
            print_queue.end_pages()
            progress('正在封装 EPUB · '+str(len(pages))+' 页')
            engine.publish(tmp,pages,k,name,rtl,display_title=title)
            master=tmp/(name+'.epub')
            stage='校验主文件'
            progress('正在校验 EPUB · '+str(len(pages))+' 页')
            engine.validate(master)
            mail_mb=kindle_mail.budget(kindle_mail.settings()) if mail else 34
            stage='生成并校验压缩版或分册'
            extra,limit_info=epub_limit.prepare(tmp,pages,k,master,rtl,target,opts['quality'],progress,mail_mb=mail_mb,strategy=opts.get('strategy'))
            # Each entry is [filename, size in MB], relative to the build directory.
            parts=[tmp / filename for filename,_size in extra.values()]
            print_queue.checkpoint()
            stage='保存成品'
            progress('正在保存成品')
            recipe=dict(options=dict(opts,target=target),marks=[m for _,_,_,_,m in items],title=title)
            records=[];written=[]
            try:
                for f in [master]+parts:
                    dst=dest(anchor)/f.name
                    digest=vault.copyin(f,dst)
                    written.append(dst)
                    if not verified(dst,digest):raise Problem('新成品写入校验失败，旧成品已保留。')
                    record=dict(name=f.name,size=f.stat().st_size,pages=reader.info(f)[0],digest=digest,batch=name,
                                members=ids,privacy=anchor['private'],created=time.time(),chapters=count,master=f==master,
                                selection=selection if f==master else [])
                    if f==master:
                        record.update(recipe=recipe,turned=[n for n,page in enumerate(pages,1) if page.get('turned')],spreads=[n for n,page in enumerate(pages,1) if page.get('spread')])
                    records.append(record)
                print_queue.checkpoint()
                stage='登记成品版本'
                register_collection(anchor,items,records,replace)
                saved=True
            except BaseException:
                for asset in written:
                    try:(asset.file if isinstance(asset,vault.Asset) else asset).unlink()
                    except OSError:pass
                raise
            stage='完成制作'
            result=f'已制作 {count} 话 · {len(pages)} 页 · EPUBCheck 通过'+reused_note(pages)
            if opts.get('strategy')=='compress':
                result+=f' · 单本 {master.stat().st_size/1e6:.2f} MB'
                if limit_info:result+=f" · Q{limit_info['quality']} · 尺寸 {limit_info['scale']:.0%}"
            elif parts:result+=' · 分为 '+str(len(parts))+' 册'
            if mail:
                # Only submit the checked temporary files, never a copy that could change on a sync drive.
                stage='准备发送附件'
                send=[delivery_copy(f,tmp/('out-'+str(j)),delivery_title(anchor),True)
                      for j,f in enumerate(parts or [master])]
                if any(f.stat().st_size>mail_mb*1000000 for f in send):raise Problem('成品已保存，附件超过邮件限额。')
                rows=[dict(id=b['id'],start=a,end=z) for b,a,z,*_ in items]
                for n,f in enumerate(send,1):
                    stage=f'发送第 {n}/{len(send)} 册'
                    progress(f'发送第 {n}/{len(send)} 册 · 已提交 {n-1} 册')
                    try:receipt=print_queue.send(n,len(send),f,mail)
                    except Exception:receipt='无法确认提交结果，请检查系统凭据存储与已发送邮件'
                    if not receipt.startswith('发件服务器已接受邮件'):
                        job_state(ids,'发送未完成',f'成品已保存 · 已提交 {n-1}/{len(send)} 册 · '+receipt)
                        return
                    save_submissions(mail,rows,partial=n<len(send))
                result=f'发件服务器已接受 {len(send)} 册 · Kindle 入库待确认'
            job_state(ids,'已完成',result)
    except Exception as e:
        # Never expose source paths, private titles, credentials or tool output.
        if isinstance(e,(Problem,cugan.ModelError)):msg=str(e)
        elif isinstance(e,epub_limit.Oversize):msg='压缩后仍超限，请改选「按大小分册」或减少章节。未自动分册。'
        elif isinstance(e,OSError) and e.errno==errno.ENOSPC:msg='可用空间不足，请检查本机和成品存储位置。'
        elif isinstance(e,PermissionError):msg='无法访问文件，请检查存储权限。'
        elif isinstance(e,FileNotFoundError):msg='所需文件不可用，请检查存储连接。'
        elif isinstance(e,(TimeoutError,subprocess.TimeoutExpired)):msg='处理超时，请重试。'
        else:msg='处理异常（'+type(e).__name__+'）。'
        if saved:
            state='发送未完成' if mail else '已完成'
            hint='请核对已发送邮件，避免重复发送。' if mail else '请在版本列表中查看。'
            job_state(ids,state,'成品已保存 · '+stage+' · '+msg+hint)
        else:
            job_state(ids,'失败','制作失败 · '+stage+' · '+msg)

@route('collection','POST')
def collection():
    d=request.json
    opts=build_options(d)
    mail=d.get('recipient','')
    web=d.get('web') is True
    if web and (mail or d.get('send') or d['target']!='web'):
        raise Problem('网页上传不能同时使用邮件。')
    if d.get('channel')=='web' and not web:raise Problem('请核对网页上传设置。')
    if mail and (d.get('send') is not True or d.get('target')!='mail' or mail!=recipient()['address']):
        raise Problem('请重新核对 Kindle 收件地址。')
    if d.get('send') and not mail:raise Problem('尚未配置 Kindle 收件地址。')
    if d.get('autoArchive'):raise Problem('自动归档已暂停，请重新确认发送。')
    entries=d.get('chapters')
    if not isinstance(entries,list) or not entries:raise Problem('请先勾选章节。')
    with changes:
        if mail:
            account=recipient()
            if mail!=account['address'] or account.get('sender','')!=d.get('sender',''):
                raise Problem('发件邮箱或收件地址已变更，请重新打开发送窗口核对。')
        items=[];seen=set();cache={}
        variants={v['member']:v['groupid'] for v in sql('select * from variants')}
        for entry in entries:
            i=entry['id']
            if i not in cache:
                b=book(i)
                if b['private'] and (not unlocked.get(i) or d.get('tokens',{}).get(i)!=unlocked[i]):abort(403)
                model_check(opts)
                if items:
                    a=items[0][0]
                    if b['private']!=a['private'] or b['demo']!=a['demo'] or not b['series'] or b['series'].casefold()!=a['series'].casefold():
                        raise Problem('请选择同一作品中的章节。')
                src=folder(b)/b['source']
                if not src.is_file() or src.is_symlink():raise Problem('原稿不可用，请检查存储位置。')
                meta=sql('select info from descriptions where id=?',i)
                toc=shared_toc(b,json.loads(meta[0]['info'])) if meta else []
                starts=[x['page'] for x in toc] if len(toc)>1 else [1]
                if not b['demo'] and not verified(src,b['digest']):raise Problem('原稿已变化，已停止处理。请检查源文件。')
                excluded=hidden_ranges(i)
                cache[i]=(b,{a:z for a,z in zip(starts,[n-1 for n in starts[1:]]+[b['pages']]) if (a,z) not in excluded})
            b,ranges=cache[i]
            start,end=entry['start'],entry['end']
            if start not in ranges or ranges[start]!=end:raise Problem('目录已发生变化，请重新选择。')
            identity=(variants.get(i,i),start)
            if identity in seen:raise Problem('同一话只需选择一个版本。')
            seen.add(identity)
            items.append((b,start,end,check_name(entry['label']),page_marks(entry.get('marks'),end-start+1,opts)))
        title=check_name(d['title'])
        replace=d.get('replace')
        replacement_record(items[0][0],items,replace)
        if mail:
            warning=repeat_warning(d,mail)
            if warning:return warning
        rows=[[b['id'],a,z,label,marks] for b,a,z,label,marks in items]
        plan=dict(opts=opts,target=d['target'],web=web,title=title,account=account if mail else None,replace=replace,reuse=bool(d.get('reuseSR',True)))
        return print_queue.enqueue('collection',list(cache),rows,plan,d,d.get('previewToken'))

@route('print-jobs','POST')
def queue_panel():return print_queue.panel(request.json)

@route('busy')
def busy():return dict(busy=bool(sql("select 1 from books where status in ('制作中','排队中')")))
if __name__=='__main__':
    if desktop.WINDOWS:
        sys.stdout.reconfigure(encoding='utf-8')
        init(native_windows=True)
    else:
        init(sys.stdin.buffer.read(32))
    server=create_server(app,host='127.0.0.1',port=0,threads=6,max_request_body_size=4*1024**3)
    port=int(server.effective_port)
    print(f'http://127.0.0.1:{port}/{key}/',flush=True)
    parent=os.getppid()
    def watch():
        while True:
            time.sleep(3)
            if os.getppid()!=parent:close_web_files();os._exit(0)
    if desktop.WINDOWS:
        # The parent owns this pipe. On Windows getppid() does not change on exit.
        def on_close():
            sys.stdin.buffer.read(1)
            close_web_files()
            os._exit(0)
        threading.Thread(target=on_close,daemon=True).start()
    else:
        threading.Thread(target=watch,daemon=True).start()
    if os.name!='nt':
        import signal
        def end_process(*_):
            close_web_files()
            os._exit(0)
        signal.signal(signal.SIGTERM,end_process)
    server.run()
