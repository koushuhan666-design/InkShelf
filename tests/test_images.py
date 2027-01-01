"""Use the actual loose-page packer and the local book APIs with synthetic images."""
from fixture import *
import json,zipfile,subprocess
from PIL import Image

source=(t.ROOT/'shelf.js').read_text(encoding='utf-8')
packer=source[source.index('const pageExt='):source.index('function droppedItems(')]
script=packer+"""
import fs from 'node:fs';
const $=()=>({});
const input=JSON.parse(fs.readFileSync(0,'utf8'));
for(const group of input){
 group.pages=group.pages.map(name=>new File([fs.readFileSync(name)],name)).sort((a,b)=>pageCompare(a.name,b.name))
}
const book=await pageArchive(input,'sample',()=>true);
process.stdout.write(Buffer.from(await book.arrayBuffer()));
"""
def pack(groups):
    return subprocess.run(['node','--input-type=module','-e',script],cwd=base,
        input=json.dumps(groups).encode(),stdout=subprocess.PIPE,check=True).stdout
def scan(data):
    return call('import-scan',dict(books=(io.BytesIO(data),'book.cbz')))['rows'][0]
names=['10.png','2.png','1.PNG']
for n,name in enumerate(names):
    Image.new('RGB',(120,160),(32+n,40,90)).save(base/name)
group=dict(path='',pages=names)
one=pack([group])
assert one==pack([dict(path='',pages=names[::-1])])
assert scan(one)['starts']==[1]
with zipfile.ZipFile(io.BytesIO(one)) as z:
    assert [z.read(i) for i in z.namelist()]==[(base/x).read_bytes() for x in names[::-1]]
data=pack([dict(path='测试/第1话',pages=names),dict(path='测试/第2话',pages=['1.PNG'])])
r=scan(data)
assert r['pages']==4 and r['starts']==[1,4]
def add():
    return call('import',dict(books=(io.BytesIO(data),'book.cbz'),loc='local',mode='nsfw',
        chapterPlans=json.dumps([dict(digest=r['digest'],starts=None)])))
result=add()
assert len(result['ids'])==1 and not add()['ids']
b=t.book(result['ids'][0])
src=t.folder(b)/b['source']
assert isinstance(src,t.vault.Asset) and src.read_bytes()==data
assert t.reader.render(src,1).getpixel((0,0))==(34,40,90)
assert len(t.enrich.parse(src)['toc'])==2
(base/'2.png').write_bytes(b'broken image')
assert '第 2 张' in scan(pack([group]))['error']
print('PASS loose image bytes, order, chapter boundaries, dedup, private reading and invalid page')
