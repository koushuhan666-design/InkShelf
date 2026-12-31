import vault
"""Read local files in place. No EPUB scripts or external resources are run."""
import io,re,zipfile,posixpath,threading
from functools import lru_cache
from urllib.parse import unquote,urlsplit
from xml.etree import ElementTree as ET
from PIL import Image,ImageOps
import engine
fitz=engine.fitz
mu=threading.RLock()
def relative(base,ref):
    url=urlsplit(ref)
    if url.scheme or url.netloc:raise ValueError('外链')
    return posixpath.normpath(posixpath.join(posixpath.dirname(base),unquote(url.path))).lstrip('/')
def xml(z,path):
    if z.getinfo(path).file_size>12*1024**2:raise ValueError('章节太大')
    return ET.fromstring(z.read(path))
def images(z):
    root=xml(z,'META-INF/container.xml').find('.//{*}rootfile').get('full-path')
    opf=xml(z,root)
    spine=opf.find('{*}spine')
    rtl=spine.get('page-progression-direction')=='rtl'
    manifest={x.get('id'):x for x in opf.findall('{*}manifest/{*}item')}
    files=[]
    for item in spine.findall('{*}itemref'):
        if item.get('linear')=='no':continue
        entry=manifest[item.get('idref')]
        path=relative(root,entry.get('href'))
        kind=entry.get('media-type','')
        if kind not in ['image/jpeg','image/png','image/webp','image/gif']:
            part=xml(z,path)
            body=part.find('.//{*}body')
            if body is None:body=part
            if ''.join(body.itertext()).strip():return [],rtl
            refs=[]
            for im in body.iter():
                if im.tag.rsplit('}',1)[-1] in ('image','img'):
                    href=im.get('src') or im.get('href') or im.get('{http://www.w3.org/1999/xlink}href')
                    if href:refs.append(relative(path,href))
            if len(refs)!=1:return [],rtl
            path=refs[0]
        z.getinfo(path);files.append(path)
    return files,rtl
def opendoc(src):
    d=vault.pdf(fitz,src)
    if d.is_reflowable:d.layout(width=520,height=730,fontsize=16)
    return d
@lru_cache(maxsize=36)
def inspect(src,size,modified):
    ext=src.suffix.lower()
    files=[];rtl=False
    if ext!='.pdf':
        with vault.archive(src) as z:
            if sum(a.file_size for a in z.infolist())>12*1024**3:raise ValueError('文件过大')
            if ext=='.epub':
                try:files,rtl=images(z)
                except (KeyError,AttributeError,ValueError,ET.ParseError):pass
            else:
                files=[e.filename for e in sorted(engine.image_entries(z),key=lambda x:[int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)',x.filename)])]
                if not files:raise ValueError('没有图片')
    if files:return len(files),files,rtl
    with mu,opendoc(src) as d:
        if d.needs_pass or not len(d):raise ValueError('文件无法打开')
        return len(d),None,rtl
def info(src):
    stat=src.stat()
    return inspect(src,stat.st_size,stat.st_mtime_ns)
def render(src,n,full=False):
    count,files,_=info(src)
    if n<1 or n>count:raise ValueError('无此页')
    if files:
        with vault.archive(src) as z:
            e=z.getinfo(files[n-1])
            if e.file_size>256*1024**2:raise ValueError('图片过大')
            with z.open(e) as entry,Image.open(entry) as im:
                if im.width*im.height>60000000:raise ValueError('像素过多')
                if not full:im.thumbnail((3100,12000))
                im=ImageOps.exif_transpose(im)
                if im.has_transparency_data:
                    bg=Image.new('RGB',im.size,'white');rgba=im.convert('RGBA')
                    bg.paste(rgba,mask=rgba.getchannel('A'));return bg
                return im.convert('RGB')
    with mu,opendoc(src) as doc:
        page=doc[n-1];scale=min(4,2700/max(page.rect.width,page.rect.height))
        pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB,alpha=False)
        return Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
def jpeg(src,n):
    buf=io.BytesIO();render(src,n).save(buf,'JPEG',quality=94,subsampling=0);buf.seek(0)
    return buf
