"""Keep fixed-layout EPUB exports under selected transport limit.
Only rewrite the temporary export. Split mode keeps a full master."""
from pathlib import Path
from PIL import Image
from xml.sax.saxutils import escape
import zipfile,io,uuid,re,math,os
import engine

CAPS={'web':190_000_000,'mail':34_000_000}
LABELS={'web':'网传','mail':'邮件'}


def jpeg_bytes(raw,q):
    with Image.open(io.BytesIO(raw)) as image:
        if image.mode not in ('L','RGB'):image=image.convert('RGB')
        buf=io.BytesIO()
        image.save(buf,'JPEG',quality=q,optimize=True,subsampling=0,dpi=(300,300))
        result=buf.getvalue()
    return result if len(result)<len(raw) else raw

def rename_xml(raw,name,new_title):
    t=raw.decode('utf-8')
    if name=='book.opf':
        t=re.sub(r'(<dc:title>).*?(</dc:title>)',lambda m:m[1]+escape(new_title)+m[2],t,count=1,flags=re.S)
        t=re.sub(r'(<dc:identifier id="uid">).*?(</dc:identifier>)',lambda m:m[1]+'urn:uuid:'+str(uuid.uuid4())+m[2],t,count=1,flags=re.S)
    elif name=='nav.xhtml':
        t=re.sub(r'(<h1>).*?(</h1>)',lambda m:m[1]+escape(new_title)+m[2],t,count=1,flags=re.S)
    return t.encode('utf-8')

def describe(path):
    return [path.name,round(path.stat().st_size/1e6,2)]

def splits(out,pages,key,stem,rtl,cap,mode,log):
    # Whole rendered pages (including spreads) are never cut to fit byte size.
    chunks=[];chunk=[];size=0
    for i,p in enumerate(pages,1):
        page=dict(p,asset=p.get('asset',f'{key}{i}.jpg'))
        n=(out/page['asset']).stat().st_size
        if n+1_000_000>cap:raise ValueError('单张图超过本分册限额；请使用轻量版')
        if chunk and size+n+1_000_000>cap:chunks.append(chunk);chunk=[];size=0
        chunk.append(page);size+=n
    if chunk:chunks.append(chunk)
    # Allocation leaves 1 MB of container overhead; verify actual bytes after each export.
    output={}
    for i,group in enumerate(chunks,1):
        sub=f'{stem}-{LABELS[mode]}-第{i:02d}册'
        path=out/(sub+'.epub')
        if not path.exists():engine.publish(out,group,key,sub,rtl)
        path.chmod(0o600)
        if path.stat().st_size>cap:raise ValueError(f'分册{i}实际超限，禁止发布')
        engine.validate(path)
        filekey=key+'epub'+('Web' if mode=='web' else 'Mail')+f'{i:02d}'
        output[filekey]=describe(path)
        log(f'{LABELS[mode]}分册 {i}/{len(chunks)} · {len(group)} 页 · {path.stat().st_size/1e6:.2f} MB · EPUBCheck通过')
    return output

def prepare(out,pages,key,src,rtl,mode,quality=95,log=lambda m:None,mail_mb=34,strategy=None):
    cap=min(CAPS[mode],mail_mb*1_000_000) if mode=="mail" else CAPS[mode]
    src=Path(src);out=Path(out)
    if src.stat().st_size<=cap:return {},None
    if strategy is None:strategy='compress' if mode=='web' else 'split'
    if strategy=='compress':
        return one_volume(src,cap,quality,log)
    if strategy!='split':raise ValueError('无效的体积处理方式')
    result=splits(out,pages,key,src.stem,rtl,cap,mode,log)
    return result,dict(mode=mode,cap=cap,parts=len(result),preferred=next(iter(result)),quality=quality)

class Oversize(Exception):
    pass

def one_volume(src,cap,quality,log):
    # All passes read the original. Keep the OPF, page geometry, spine and title.
    with zipfile.ZipFile(src) as book:
        images=[i for i in book.infolist() if i.filename.lower().endswith('.jpg')]
        if not images:raise Oversize()
        sample=[book.read(images[j]) for j in sorted({round(i*(len(images)-1)/11) for i in range(12)})]
    def encode(raw,q,scale):
        if scale==1:return jpeg_bytes(raw,q)
        with Image.open(io.BytesIO(raw)) as im:
            im.thumbnail(tuple(max(1,round(d*scale)) for d in im.size),Image.Resampling.LANCZOS)
            buf=io.BytesIO()
            im.save(buf,'JPEG',quality=q,optimize=True,subsampling=0,dpi=(300,300))
            return min((buf.getvalue(),raw),key=len)
    options=[(q,1) for q in (94,93,92,91,90,88,86,84,82,80,76,72,68) if q<quality]
    options.extend((74,v) for v in (.9,.8,.7,.6,.5))
    total=sum(map(len,sample))
    guess=len(options)-1
    for j,(q,scale) in enumerate(options):
        if sum(len(encode(raw,q,scale)) for raw in sample)*src.stat().st_size<cap*.99*total:
            guess=j;break
    # Verify real bytes. When samples overestimate size, test a better quality too.
    low,high=-1,len(options)
    best=None
    dst=src.with_suffix('.fit.epub')
    try:
        while high-low>1:
            q,scale=options[guess]
            log(f'压成一本 · Q{q} · 像素尺寸 {scale:.0%}')
            with zipfile.ZipFile(src) as zi,zipfile.ZipFile(dst,'w') as zo:
                for item in zi.infolist():
                    raw=zi.read(item)
                    if item.filename.lower().endswith('.jpg'):raw=encode(raw,q,scale)
                    zo.writestr(item,raw)
                    if zo.fp.tell()>cap:break
            if dst.stat().st_size<=cap:
                high=guess
                best=src.with_suffix('.best.epub')
                dst.replace(best)
            else:low=guess
            guess=(high+low)//2 if high<len(options) else min(len(options)-1,low+1+max(0,low//5))
        if not best:raise Oversize()
        engine.validate(best)
        q,scale=options[high]
        best.replace(src)
        log(f'压成一本 · {src.stat().st_size/1e6:.2f} MB · Q{q} · EPUBCheck 通过')
        return {},dict(parts=1,cap=cap,quality=q,scale=scale)
    finally:
        dst.unlink(missing_ok=True)
        if best:best.unlink(missing_ok=True)
