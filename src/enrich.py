import vault
"""Local catalogue metadata and per-page GPU rendering."""
import io, re, zipfile, os, threading, tempfile, subprocess, html
from pathlib import Path
import numpy as np
import cv2 as cv
from PIL import Image
import reader
from functools import lru_cache
from xml.etree import ElementTree as ET
ROOT=Path(__file__).resolve().parent
samples={
 'isle':'海边的小镇有一座灯塔。风向转南的那一天，一封没有寄信地址的信随着潮水漂到了岸边。',
 'peak':'从松林出发，穿过群山与湖泊。这本由山间回声和湖畔小屋串起的短篇集，记录了两段安静的山野旅程。',
 'lake':'山风停下来，远处的湖面映出一间小屋。',
 'stars':'夜幕降临，观察者在山顶架起望远镜，沿着星星的轨迹寻找回家的方向。',
 'dune':'夕阳落下之前，最后一趟列车驶入沙丘深处。窗外是无边的沙海和长长的铁轨。',
 'moon':'月光指引着旅人，越过远山，驶入深蓝的夜色。',
 'eve':'灯塔旁边的小小观测所，每天记录着太阳落入大海的时刻。'}
def text(s,lim=1200):
    return re.sub(r'\s+',' ',html.unescape(re.sub('<[^>]+>',' ',s or ''))).strip()[:lim]
def guess(title):
    title=re.sub(r'^【([^】]+)】',r'\1 ',title)
    m=re.match(r'^(.+?)(?:[\s._\-·\[【（(]*)(?:第\s*[0-9零〇一二三四五六七八九十百两千]+(?:\.\d+)?\s*[话話卷册冊章节回集期部]|(?:vol(?:ume)?|ch(?:apter)?)\.?\s*\d+|\d+\s*[话話卷册冊回集])',title,re.I)
    if not m:m=re.match(r'^(.+?)(?:[ ._\-]+|[【\[（(])\d{1,3}(?:[\]】）)]|$|[\s_\-])',title)
    return m[1].strip(' ._-·')[:80] if m else ''
def parse(src):
    ext=src.suffix.lower();series=author=summary=number=''
    toc=[]
    try:
        count,files,rtl=reader.info(src)
        if ext=='.pdf' or (ext=='.epub' and not files):
            with reader.mu,reader.opendoc(src) as doc:
                embedded=doc.metadata.get('title');author=doc.metadata.get('author');summary=doc.metadata.get('subject')
                toc=[(p,t) for level,t,p in doc.get_toc() if level==1 and 1<=p<=count]
            if ext=='.pdf':return dict(pdfTitle=text(embedded,100),author=text(author,100),summary=text(summary),toc=clean(toc,count))
        with vault.archive(src) as z:
            if ext=='.epub':
                root=reader.xml(z,'META-INF/container.xml').find('.//{*}rootfile').get('full-path')
                opf=reader.xml(z,root)
                meta=opf.find('{*}metadata')
                author=meta.findtext('{*}creator') or author;summary=meta.findtext('{*}description') or summary
                for el in meta.findall('{*}meta'):
                    if el.get('name')=='calibre:series':series=el.get('content')
                    if el.get('property')=='belongs-to-collection':series=el.text
                    if el.get('name')=='calibre:series_index':number=el.get('content')
                    if el.get('property')=='group-position':number=el.text
                if files:
                    man={it.get('id'):it for it in opf.findall('{*}manifest/{*}item')}
                    hrefs=[reader.relative(root,man[x.get('idref')].get('href')) for x in opf.findall('{*}spine/{*}itemref') if x.get('linear')!='no']
                    pageMap={v:j+1 for j,v in enumerate(hrefs)}
                    for it in man.values():
                        nav='nav' in it.get('properties','').split()
                        if not nav and it.get('media-type')!='application/x-dtbncx+xml':continue
                        path=reader.relative(root,it.get('href'));tree=reader.xml(z,path)
                        if nav:
                            element=next((n for n in tree.iterfind('.//{*}nav') if 'toc' in n.get('{http://www.idpf.org/2007/ops}type','').split()),None)
                            if element is None:continue
                            links=[(a.get('href'),''.join(a.itertext())) for a in element.findall('.//{*}a')]
                        else:links=[(a.find('{*}content').get('src'),a.findtext('{*}navLabel/{*}text')) for a in tree.findall('.//{*}navPoint') if a.find('{*}content') is not None]
                        candidate=[]
                        for pathref,name in links:
                            pn=pageMap.get(reader.relative(path,pathref or ''))
                            if pn and name:candidate.append((pn,name))
                        if clean(candidate,count):toc=candidate;break
            else:
                last=''
                for j,f in enumerate(files,1):
                    group=os.path.dirname(f)
                    if group!=last and group:toc.append((j,os.path.basename(group)))
                    last=group
                # A numeric folder with multiple images is a chapter, unlike a numeric page link.
                if len(toc)>1 and all(re.fullmatch(r'\d+',name) for _,name in toc) and any(q-p>1 for (p,_),(q,_) in zip(toc,toc[1:]+[(count+1,'')])):
                    toc=[(p,'第 '+name+' 话') for p,name in toc]
                cm=next((f for f in z.namelist() if f.lower().endswith('comicinfo.xml')),None)
                if cm:
                    tree=reader.xml(z,cm)
                    series=tree.findtext('Series');number=tree.findtext('Number')
                    author=tree.findtext('Writer') or tree.findtext('Penciller')
                    summary=tree.findtext('Summary')
    except Exception:pass
    return dict(series=text(series,80),author=text(author,100),summary=text(summary),number=text(number,14),toc=clean(toc,999999))
def clean(toc,count):
    import unicodedata
    unique={p:text(n,100) for p,n in reversed(toc) if n and 0<p<=count}
    if len(unique)<2:return []
    page_re=re.compile(r'(?:(?:第\s*)?\d+\s*(?:页|頁|ページ|p|/\s*\d+)?|(?:pages?|p|pg|img|image|页|頁|ページ)[. _-]*\d+)(?:\.(?:jpe?g|png|x?html?))?',re.I)
    labels={p:unicodedata.normalize('NFKC',n).strip() for p,n in unique.items()}
    page_ids={p for p,n in labels.items() if page_re.fullmatch(n)}
    covers={p for p,n in labels.items() if n.lower() in ('封面','封底','cover','表紙','裏表紙','back cover','版权页','版權頁')}
    # Page navigation may include a cover and a final publisher marker.
    if page_ids:
        real={p:n for p,n in unique.items() if p not in page_ids|covers}
        if len(real)<2:return []
        unique=real
    if min(unique)>1:unique[1]='封面'
    return [dict(page=p,title=unique[p]) for p in sorted(unique)]

def chapters(info,count):
    # Also normalize catalogues cached by earlier versions without touching library files.
    return clean([(v['page'],v['title']) for v in info.get('toc',[])],count)

gpu=threading.Lock()
@lru_cache(maxsize=6)
def upscale(src,stamp,n,method,scratch=None):
    im=reader.render(src,n)
    if im.width*im.height>12000000 or max(im.size)>11000:return None
    if im.width*im.height>4500000 or max(im.size)>6500:
        factor=min((4500000/(im.width*im.height))**.5,6500/max(im.size))
        im=im.resize((max(1,round(im.width*factor)),max(1,round(im.height*factor))),Image.Resampling.LANCZOS)
    import v4,engine,anime4k
    a=cv.cvtColor(np.asarray(im.convert('RGB')),cv.COLOR_RGB2YCrCb)
    with engine.render_lock,tempfile.TemporaryDirectory(prefix='ink-reader-',dir=scratch) as tmp:
        path=Path(tmp)
        previous=getattr(v4.policy,'directory',None)
        try:
            v4.policy.directory=path
            clean=v4.prepare_scan(a[:,:,0].copy(),'periodic',lambda _:None,'balanced' if method=='balanced' else 'fast')
        finally:v4.policy.directory=previous
        if method=='anime':
            y=anime4k.run(clean)
        else:
            tools=ROOT/'opencomic'
            if not cv.imwrite(str(path/'in.png'),cv.cvtColor(clean,cv.COLOR_GRAY2BGR)):raise IOError()
            subprocess.run([str(tools/'upscayl'),'-m',str(tools/'models/upscale/models'),'-n','opencomic-ai-upscale-2x-'+method+'-v3','-z','2','-s','2','-A','16','-t','512','-p','-i',str(path/'in.png'),'-o',str(path/'out.png')],check=True,capture_output=True,timeout=60)
            y=cv.imread(str(path/'out.png'),cv.IMREAD_GRAYSCALE)
        # Mix a little of the cleaned input back in to limit ringing. Keep page colour.
        y=cv.addWeighted(y,.69,cv.resize(clean,None,fx=2,fy=2,interpolation=cv.INTER_CUBIC),.31,0)
        chroma=cv.resize(a[:,:,1:],(im.width*2,im.height*2),interpolation=cv.INTER_CUBIC)
        output=cv.cvtColor(cv.merge([y,chroma]),cv.COLOR_YCrCb2BGR)
    if output.shape[:2]!=(im.height*2,im.width*2):raise ValueError('尺寸异常')
    return cv.imencode('.png',output,[cv.IMWRITE_PNG_COMPRESSION,2])[1].tobytes()

def page_manifest(src):
    """Index every image in reading order, independent of the container and filenames."""
    import hashlib, struct
    _,files,_=reader.info(src)
    if not files:return None
    digest=hashlib.sha256()
    with vault.archive(src) as z:
        for name in files:
            entry=z.getinfo(name)
            digest.update(struct.pack('>QI',entry.file_size,entry.CRC))
    return digest.hexdigest()

def chapter_id(title,meta):
    match=re.search(r'(?:第\s*|vol(?:ume)?[. ]*|ch(?:apter)?[. ]*)([零〇一二三四五六七八九十百两千]+|\d+(?:\.\d+)?)',title,re.I)
    if not match:match=re.search(r'(?:^|[ _【\[(-])(\d+(?:\.\d+)?)(?:$|[ 话話卷册冊回集】\])_-])',title)
    value=meta.get('number') or (match[1] if match else '')
    if re.fullmatch(r'\d+(?:\.\d+)?',value):return str(float(value))
    return value

def reading_style(src,title):
    """Inspect a few page headers, not the full artwork. Direction comes from the publication when provided."""
    count,files,rtl=reader.info(src)
    positions=sorted({min(count,2),(count+1)//2,count if count<4 else count-1})
    ratios=[]
    hint='rtl' if rtl else ''
    try:
        if files:
            with vault.archive(src) as z:
                if src.suffix.lower()=='.epub':
                    path=reader.xml(z,'META-INF/container.xml').find('.//{*}rootfile').get('full-path')
                    spine=reader.xml(z,path).find('{*}spine')
                    hint=spine.get('page-progression-direction',hint)
                else:
                    cm=next((name for name in z.namelist() if name.lower().endswith('comicinfo.xml')),None)
                    if cm:
                        manga=(reader.xml(z,cm).findtext('Manga') or '').strip().lower()
                        if manga=='yesandrighttoleft':hint='rtl'
                for page in positions:
                    with z.open(files[page-1]) as stream,Image.open(stream) as im:
                        ratios.append(im.height/im.width)
        elif src.suffix.lower()=='.pdf':
            with reader.mu,reader.opendoc(src) as doc:
                if doc.xref_get_key(doc.pdf_catalog(),'ViewerPreferences/Direction')[1]=='/R2L':hint='rtl'
                for page in positions:
                    rect=doc[page-1].rect
                    ratios.append(rect.height/rect.width)
    except Exception:pass
    if (ratios and sum(r>=2.25 for r in ratios)>len(ratios)/2) or re.search(r'条漫|條漫|长条漫画|webtoon',title,re.I):return 'scroll'
    if hint in ('ltr','rtl'):return hint
    if re.search(r'日漫|右[向到往]左|右開|右开|右綴|右とじ|\brtl\b',title,re.I):return 'rtl'
    return 'ltr'

def catalogue(query,private=False):
    import requests
    r=requests.post('https://api.bgm.tv/v0/search/subjects',params={'limit':16},
        headers={'User-Agent':'InkShelf/2.1.17 (local manga catalogue)'},
        json={'keyword':query,'filter':{'type':[1],**({} if private else {'nsfw':False})}},
        timeout=(4,10),allow_redirects=False)
    r.raise_for_status()
    from title_language import simplify,chinese_title
    matches=[]
    for item in r.json()['data']:
        if (not private and item.get('nsfw')) or item.get('platform') not in ('漫画','漫畫'):continue
        credits=[]
        for row in item.get('infobox') or []:
            if row.get('key') not in ('作者','原作','作画','作畫','漫画','漫畫','脚本'):continue
            values=row.get('value')
            for name in values if isinstance(values,list) else [values]:
                name=name.get('v') if isinstance(name,dict) else name
                if isinstance(name,str) and name.strip() and name not in credits:credits.append(name)
        name=text(item.get('name_cn') or item['name'],80)
        untranslated=not chinese_title(name)
        if not untranslated:name=simplify(name)
        matches.append(dict(name=name,untranslated=untranslated,original=text(item.get('name'),80),
                            author=text('、'.join(credits),100),year=(item.get('date') or '')[:4],
                            summary=text(item.get('summary')),id=int(item['id'])))
    return matches[:8]

def pdf_group(title,embedded=''):
    """Separate the work, numbered volume and split order without changing the source PDF."""
    import unicodedata
    def clean_name(name):
        return unicodedata.normalize('NFKC',name).strip(' _.-·【】[]()《》')
    name=unicodedata.normalize('NFKC',title).strip()
    tag=clean_name(embedded)
    if re.fullmatch(r'(?i)(?:untitled|document|scan|扫描件|未命名|[\d _.-]+)(?:\.pdf)?',tag):tag=''
    if re.fullmatch(r'(?i)(?:scan|document|file|pdf|扫描件|新建文档)?[\d\s_.()-]+',name) and tag:
        name=tag if guess(tag) else tag+' '+name
    part=0;partName=''
    match=re.search(r'(?i)(?:[\s._\-【\[(]*)(?:(?:part|pt|分段|分卷文件)\s*[._-]?\s*(\d{1,4})|第\s*(\d{1,4})\s*(?:部分|段)|([上中下])(?:篇|半册|册|篇章)?|[\[(【](\d+)\s*(?:/|of)\s*\d+)[\])】]*$',name)
    if match and match.start() and (not match[3] or len(match[0])>1 or name[match.start()-1] in '卷册集'):
        if match[3]:partName=match[3]+'段'
        part=int(match[1] or match[2] or match[4] or {'上':1,'中':2,'下':3}.get(match[3],0))
        name=name[:match.start()].strip(' _-·.')
    marker=re.search(r'(?i)(?:第\s*)?([0-9零〇一二三四五六七八九十百千两]+)\s*[卷冊册]|(?:vol(?:ume)?|(?<![a-z])v|卷|册)\.?\s*(\d+)',name)
    volume=''
    if marker:
        num=marker[1] or marker[2]
        volume='第'+(str(int(num)) if num.isdigit() else num)+'卷'
        work=clean_name(name[:marker.start()])
        remainder=clean_name(name[marker.end():])
        if not part and re.fullmatch(r'\d{1,3}',remainder):part=int(remainder)
    else:
        work=clean_name(guess(name))
        plain=re.fullmatch(r'(.+?[^0-9])([0-9]{2,3})',name)
        if not work and plain and plain[2].startswith('0'):work=clean_name(plain[1])
        if not work and part:work=clean_name(name)
        if not work and tag and guess(tag):work=clean_name(guess(tag))
    if re.fullmatch(r'(?i)(?:\d+|part|pt|scan|file|document|pdf|扫描件|未命名|新建文档)',work):work=''
    if not work and tag and not re.fullmatch(r'(?i)(?:part|scan|untitled|document|[0-9_. -]+)',tag) and (part or marker or re.fullmatch(r'(?i)(?:part|scan|扫描件|pdf)?[\d ._-]+',title)):
        work=clean_name(guess(tag) or tag)
    if part and not volume:volume='分段'
    return dict(series=work[:80],volume=volume,part=part,partName=partName)
