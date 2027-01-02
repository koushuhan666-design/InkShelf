"""A removed and reimported source must not inherit the earlier file's super-resolution pages."""
from fixture import *
from PIL import Image
import sr_store,zipfile
raw=io.BytesIO();page=io.BytesIO();enhanced=io.BytesIO()
Image.new('RGB',(121,159),'white').save(page,'PNG')
Image.new('RGB',(242,318),'black').save(enhanced,'PNG')
with zipfile.ZipFile(raw,'w') as z:z.writestr('page.png',page.getvalue())
def add():
    i=call('import',dict(books=(io.BytesIO(raw.getvalue()),'pages.cbz'),mode='sfw',loc='local'))['ids'][0]
    b=t.book(i);src=t.folder(b)/b['source']
    return i,sr_store.Store(src)
def size(i,saved):
    code=call('read/'+i,{})['id']
    return Image.open(io.BytesIO(call('leaf/'+code+'/1'+('?stored=1' if saved else '')))).size
i,old=add()
assert size(i,True)==(121,159) and not old.read(1)
old.save(1,'anime',enhanced.getvalue())
assert size(i,True)==(242,318) and size(i,False)==(121,159)
call('forget/'+i,{})
j,fresh=add()
assert i!=j and old.version!=fresh.version
assert not fresh.read(1) and size(j,True)==(121,159)
assert old.read(1)
call('sr-clear',{})
assert not old.read(1)
print('Reading without SR, saved vs raw, removal, reimport and cleanup passed')
