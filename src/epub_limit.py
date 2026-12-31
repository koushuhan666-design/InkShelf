"""Keep fixed-layout EPUB exports under selected transport limit.
No source modification, no sends, preserve the high quality master."""
from pathlib import Path
from PIL import Image
from xml.sax.saxutils import escape
import zipfile,io,uuid,re,math,os
import engine

CAPS={'web':190_000_000,'mail':34_000_000}
LABELS={'web':'网传','mail':'邮件'}
QUALITY=(92,90,88,85)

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

def estimate(src,qualities):
    with zipfile.ZipFile(src) as z:
        images=[i for i in z.infolist() if re.fullmatch(r'\d+\.jpg',i.filename)]
        if not images:return {}
        ids=sorted(set(round(k*(len(images)-1)/max(min(11,len(images)-1),1)) for k in range(min(12,len(images)))))
        sample=[z.read(images[i]) for i in ids];denom=sum(map(len,sample))
        ratio={q:sum(len(jpeg_bytes(b,q)) for b in sample)/denom for q in qualities}
        return {q:round(src.stat().st_size*r) for q,r in ratio.items()}

def recompress(src,dst,q):
    with zipfile.ZipFile(src) as zi,zipfile.ZipFile(dst,'w') as zo:
        for item in zi.infolist():
            raw=zi.read(item)
            if item.filename.lower().endswith('.jpg'):
                raw=jpeg_bytes(raw,q)
            elif item.filename in ('book.opf','nav.xhtml'):
                raw=rename_xml(raw,item.filename,dst.stem)
            zo.writestr(item,raw)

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

def prepare(out,pages,key,src,rtl,mode,quality=95,log=lambda m:None,mail_mb=34):
    cap=min(CAPS[mode],mail_mb*1_000_000) if mode=="mail" else CAPS[mode]
    src=Path(src);out=Path(out)
    if src.stat().st_size<=cap:
        return {},None
    log(f'成品 {src.stat().st_size/1e6:.2f} MB 超过{LABELS[mode]}安全限额 {cap/1e6:.0f} MB，保留原件')
    # Web: keep one volume whenever mild JPEG recompression is enough. Mail: never
    # grind a large book down to unreadable quality; split original rendered pages.
    possible=[q for q in QUALITY if q<quality]
    if possible and (mode=='web' or src.stat().st_size<=cap*1.6):
        est=estimate(src,possible)
        viable=[q for q in possible if est.get(q,10**15)<cap*.985]
        if viable:
            first=viable[0]
            for q in [x for x in possible if x<=first]:
                stem=src.stem+'-'+LABELS[mode]+f'Q{q}'
                dst=out/(stem+'.epub')
                created=not dst.exists()
                if created:
                    try:recompress(src,dst,q)
                    except Exception:
                        if dst.exists():dst.unlink()
                        raise
                dst.chmod(0o600)
                actual=dst.stat().st_size
                if actual<=cap:
                    engine.validate(dst)
                    fk=key+'epub'+('Web' if mode=='web' else 'Mail')
                    log(f'{LABELS[mode]}限额版 · Q{q} · {actual/1e6:.2f} MB · 分辨率保持 · EPUBCheck通过')
                    return {fk:describe(dst)},{'mode':mode,'cap':cap,'preferred':fk,'quality':q,'parts':1}
                if created:dst.unlink()
    result=splits(out,pages,key,src.stem,rtl,cap,mode,log)
    return result,{'mode':mode,'cap':cap,'preferred':next(iter(result)),'quality':quality,'parts':len(result)}
