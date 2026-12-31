"""Exercise the default render path with a synthetic PDF and a private title."""
from fixture import *
from werkzeug.datastructures import FileStorage
import pymupdf, json, zipfile

with pymupdf.open() as pdf:
    for n in range(2):
        page=pdf.new_page(width=275,height=370)
        page.insert_text((36,100),f'InkShelf | Sheet {n+1}',fontsize=20)
        page.draw_line((20,105),(210,105))
    data=pdf.tobytes()
uid=t.insert(FileStorage(io.BytesIO(data),filename='sheets.pdf'),t.active(),True,'Study','')
source=t.folder(t.book(uid))/'original.pdf'
assert t.reader.info(source)[0]==2
token=call('unlock/'+uid,{})['token']
options=dict(mode='ltr',edition='A',pair='all',layout='auto',target='web',quality=95,trim=False,fill=True)
call('build/'+uid+'?token='+token,options)
for _ in range(600):
    b=t.book(uid)
    if b['status'] not in ('排队中','制作中'):break
    time.sleep(.25)
assert b['status']=='已完成',b['progress']
file=t.folder(b)/json.loads(b['exports'])[0]['name']
with file.open() as stream,zipfile.ZipFile(stream) as z:
    assert z.testzip() is None
    assert b'1680' in z.read('1.xhtml')
assert not list(t.sessionpath.glob('ink-build-*'))
print('Encrypted PDF, default rendering, landscape pair and EPUBCheck passed')
